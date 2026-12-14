"""Shot splitter worker: source video (upload or YouTube URL) -> Part-01..N.

Params arrive as a JSON string arg from the queue:
  {"kind": "url", "url": ..., "count": N}
  {"kind": "upload", "key": "shots/uploads/...", "filename": ..., "count": N}
Parts are even duration slices, re-encoded MP4s + thumbnails in R2 under
shots/{job_id}/, plus a manifest.json and a parts.zip for download-all.
"""
from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from app.db import AsyncSessionLocal
from app.models import Job
from app.storage import get_storage

MAX_ATTEMPTS = 3


def run_shot_job(job_id: int, arg: str | None = None) -> None:
    asyncio.run(_run_shot_job(job_id, arg))


async def _log(session, job: Job, msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    job.log = ((job.log or "") + f"\n[{ts}] {msg}").strip()
    await session.commit()


async def _set_progress(session, job: Job, pct: int) -> None:
    job.progress = pct
    await session.commit()


async def _fail(session, job: Job, error: str, retryable: bool = True, arg: str | None = None) -> None:
    job.error = error
    if retryable and job.attempts < MAX_ATTEMPTS:
        job.status = "queued"
        job.finished_at = None
        await _log(session, job, f"Attempt {job.attempts} failed: {error} — retrying")
        import redis
        from rq import Queue

        from app.config import settings

        conn = redis.from_url(settings.REDIS_URL)
        Queue("default", connection=conn).enqueue(
            "app.workers.shot_job.run_shot_job",
            job.id,
            arg,
            job_timeout=60 * 60,
            result_ttl=24 * 3600,
        )
        await session.commit()
        return
    job.status = "failed"
    job.finished_at = datetime.now(timezone.utc)
    await _log(session, job, f"Failed: {error}")
    await session.commit()


def plan_parts(total_seconds: float, count: int) -> list[tuple[float, float]]:
    """Even split: [(start, duration), ...] — last part takes the remainder."""
    count = max(1, int(count))
    seg = total_seconds / count
    out = []
    for i in range(count):
        start = i * seg
        dur = seg if i < count - 1 else max(0.1, total_seconds - start)
        out.append((round(start, 3), round(dur, 3)))
    return out


def yt_download_strategies(cookies_path: str | None = None) -> list[list[str]]:
    """yt-dlp argument variants to try, in order. YouTube bot-checks datacenter
    IPs on the web client ('Sign in to confirm you're not a bot'); the iOS/
    Android player clients frequently pass where web fails. If an exported
    cookies.txt exists in storage (secrets/yt_cookies.txt), it is passed on
    every attempt — that is the reliable path."""
    strategies: list[list[str]] = []
    cookie_args = ["--cookies", cookies_path] if cookies_path else []
    for client in (None, "ios", "android", "web_safari"):
        args: list[str] = []
        if client:
            args += ["--extractor-args", f"youtube:player_client={client}"]
        strategies.append(args + cookie_args)
    return strategies


def _probe_duration(path: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120,
    )
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {r.stderr[-400:]}")
    return float(r.stdout.strip())


def _ffmpeg(args: list[str], timeout: int = 1800) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["ffmpeg", "-y", *[str(a) for a in args]],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=timeout,
    )


async def _run_shot_job(job_id: int, arg: str | None = None) -> None:
    try:
        params = json.loads(arg or "{}")
    except Exception:
        params = {}
    kind = params.get("kind")
    count = max(1, min(100, int(params.get("count") or 10)))

    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job:
            return
        if job.status == "cancelled":
            return
        job.status = "running"
        job.attempts += 1
        job.progress = 0
        job.error = None
        await session.commit()
        await _log(session, job, f"Shot split started (attempt {job.attempts}, {count} shots)")

        storage = get_storage()
        tmpdir = Path(tempfile.mkdtemp(prefix="faceless-shots-"))
        try:
            src: Path | None = None
            source_label = ""
            if kind == "url":
                url = str(params.get("url") or "")
                source_label = url
                await _log(session, job, f"Downloading: {url}")
                await _set_progress(session, job, 10)
                # Optional exported YouTube cookies (most reliable vs bot-check)
                cookies_path: str | None = None
                try:
                    if storage.exists("secrets/yt_cookies.txt"):
                        cp = tmpdir / "cookies.txt"
                        cp.write_bytes(storage.read_bytes("secrets/yt_cookies.txt"))
                        cookies_path = str(cp)
                        await _log(session, job, "Using saved YouTube cookies")
                except Exception:
                    cookies_path = None
                dl = None
                for extra in yt_download_strategies(cookies_path):
                    # clean partials from a failed attempt
                    for stale in tmpdir.glob("src.*"):
                        stale.unlink(missing_ok=True)
                    dl = subprocess.run(
                        [sys.executable, "-m", "yt_dlp", "--no-playlist",
                         "-f", "bv*[height<=1080]+ba/b[height<=1080]/b",
                         "--merge-output-format", "mp4",
                         "-o", str(tmpdir / "src.%(ext)s"), *extra, url],
                        capture_output=True, text=True,
                        stdin=subprocess.DEVNULL, timeout=1800,
                    )
                    if dl.returncode == 0 and list(tmpdir.glob("src.*")):
                        break
                if dl is None or dl.returncode != 0:
                    tail = (dl.stderr[-300:] if dl else "no attempt ran")
                    await _fail(
                        session, job,
                        "YouTube blocked the server download (bot check). "
                        "Either download the video on your device and use the "
                        f"Upload tab, or ask the admin to add YouTube cookies. Details: {tail}",
                        retryable=False,
                    )
                    return
                candidates = [p for p in tmpdir.glob("src.*") if p.suffix.lower() != ".part"]
                if not candidates:
                    await _fail(session, job, "YouTube download produced no file", retryable=False)
                    return
                src = candidates[0]
            elif kind == "upload":
                key = str(params.get("key") or "")
                source_label = str(params.get("filename") or key)
                ext = Path(key).suffix or ".mp4"
                src = tmpdir / f"src{ext}"
                from app.workers.render_job import _localize

                _localize(storage, f"/files/{key}", src)
                await _log(session, job, f"Source uploaded: {source_label}")
            else:
                await _fail(session, job, f"Unknown shots source kind: {kind!r}", retryable=False)
                return

            await _set_progress(session, job, 15)
            try:
                total = _probe_duration(src)
            except Exception as e:
                await _fail(session, job, f"Could not read source video: {e}", retryable=False)
                return
            if total <= 0:
                await _fail(session, job, "Source video has zero duration", retryable=False)
                return
            plans = plan_parts(total, count)
            await _log(session, job, f"Duration {total:.1f}s -> {len(plans)} parts")

            parts: list[dict] = []
            for i, (start, dur) in enumerate(plans):
                await session.refresh(job)
                if job.status == "cancelled":
                    await _log(session, job, "Stopped by user — keeping finished parts")
                    return
                label = f"Part-{i + 1:02d}"
                part_path = tmpdir / f"part-{i + 1:02d}.mp4"
                r = _ffmpeg([
                    "-ss", f"{start:.3f}", "-i", str(src), "-t", f"{dur:.3f}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                    "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
                    str(part_path),
                ])
                if r.returncode != 0:
                    await _fail(session, job, f"{label} encode failed: {r.stderr[-400:]}", arg=arg)
                    return
                thumb_path = tmpdir / f"part-{i + 1:02d}.jpg"
                mid = start + min(dur / 2, 5.0)
                tr = subprocess.run(
                    ["ffmpeg", "-y", "-ss", f"{mid:.3f}", "-i", str(src),
                     "-frames:v", "1", "-vf", "scale=320:-1", str(thumb_path)],
                    capture_output=True, text=True,
                    stdin=subprocess.DEVNULL, timeout=120,
                )
                part_key = f"shots/{job.id}/part-{i + 1:02d}.mp4"
                with open(part_path, "rb") as fh:
                    part_url = storage.put_file(part_key, fh, "video/mp4")
                thumb_url = None
                thumb_key = None
                if tr.returncode == 0 and thumb_path.exists():
                    thumb_key = f"shots/{job.id}/part-{i + 1:02d}.jpg"
                    with open(thumb_path, "rb") as fh:
                        thumb_url = storage.put_file(thumb_key, fh, "image/jpeg")
                parts.append({
                    "index": i + 1,
                    "label": label,
                    "key": part_key,
                    "url": part_url,
                    "thumb_url": thumb_url,
                    "thumb_key": thumb_key,
                    "duration": dur,
                    "start": start,
                    "size": part_path.stat().st_size,
                })
                await _set_progress(session, job, int(15 + 70 * (i + 1) / len(plans)))
                await _log(session, job, f"{label} saved ({dur:.1f}s)")

            zip_url = None
            try:
                zip_path = tmpdir / "parts.zip"
                with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                    for p in parts:
                        zf.write(tmpdir / f"part-{p['index']:02d}.mp4", arcname=f"{p['label']}.mp4")
                with open(zip_path, "rb") as fh:
                    zip_url = storage.put_file(f"shots/{job.id}/parts.zip", fh, "application/zip")
            except Exception as e:
                await _log(session, job, f"ZIP creation failed (parts still available): {e}")

            manifest = {
                "job_id": job.id,
                "source": source_label,
                "count": len(parts),
                "duration": round(total, 3),
                "parts": parts,
                "zip_url": zip_url,
            }
            storage.put_bytes(
                f"shots/{job.id}/manifest.json",
                json.dumps(manifest).encode("utf-8"),
                "application/json",
            )
            job.status = "done"
            job.progress = 100
            job.finished_at = datetime.now(timezone.utc)
            await _log(session, job, f"Done — {len(parts)} parts ready")
            await session.commit()
        except subprocess.TimeoutExpired as e:
            await _fail(session, job, f"Timed out: {e}", arg=arg)
        except Exception as e:
            await _fail(session, job, str(e), arg=arg)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
