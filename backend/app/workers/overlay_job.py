"""Quick overlay apply/remove worker (no full re-render).

apply:  backs up the current final/short to *_clean.mp4 (first time),
        then burns the ad playlist onto copies in ONE encode pass
        (audio stream copied untouched — music/voice mix preserved).
remove: restores the clean masters instantly (stream copy).
"""
from __future__ import annotations

import asyncio
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.db import AsyncSessionLocal
from app.models import Channel, Job, Video
from app.render.assemble import OVERLAY_POSITIONS, text_layer
from app.services.overlay import effective_items
from app.storage import get_storage
from app.workers.render_job import _key_from_url, _localize

MAX_ATTEMPTS = 3


def run_overlay_job(job_id: int, mode: str = "apply") -> None:
    asyncio.run(_run_overlay_job(job_id, (mode or "apply").strip().lower()))


async def _log(session, job: Job, msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    job.log = ((job.log or "") + f"\n[{ts}] {msg}").strip()
    await session.commit()


def _requeue(job_id: int, mode: str) -> None:
    import redis
    from rq import Queue

    conn = redis.from_url(settings.REDIS_URL)
    Queue("default", connection=conn).enqueue(
        "app.workers.overlay_job.run_overlay_job",
        job_id,
        mode,
        job_timeout=30 * 60,
        result_ttl=24 * 3600,
    )


async def _fail(session, job: Job, error: str, mode: str, retryable: bool = True) -> None:
    job.error = error
    if retryable and job.attempts < MAX_ATTEMPTS:
        job.status = "queued"
        job.finished_at = None
        await _log(session, job, f"Attempt {job.attempts} failed: {error} — retrying")
        _requeue(job.id, mode)
    else:
        job.status = "failed"
        job.finished_at = datetime.now(timezone.utc)
        await _log(session, job, f"Failed: {error}")
        await session.commit()


def _window(total: int, start: int, seconds: int) -> str:
    return f"enable='between(mod(t,{total}),{start},{start + seconds})'"


def _apply_overlays(video_in: Path, out: Path, items: list[dict]) -> None:
    """Single encode pass burning the ad playlist onto video_in (audio copied)."""
    inputs: list[str] = ["-i", str(video_in)]
    image_items = []
    next_idx = 1
    total = sum(int(it.get("seconds") or 30) for it in items) or 1
    starts, acc = [], 0
    for it in items:
        starts.append(acc)
        acc += int(it.get("seconds") or 30)

    filters: list[str] = []
    cur = "0:v"
    step = 0
    for i, it in enumerate(items):
        kind = str(it.get("kind") or "").strip().lower()
        secs = int(it.get("seconds") or 30)
        win = _window(total, starts[i], secs)
        nxt = f"v{step}"
        if kind in ("scroll", "text") and (it.get("text") or "").strip():
            pos = "top" if str(it.get("position") or "").startswith("top") else "bottom"
            if kind == "scroll":
                tkind, tpos = "ticker", pos
            elif str(it.get("style") or "banner").strip().lower() == "scorebug":
                tkind, tpos = "scorebug", it.get("position") or "top-left"
            else:
                tkind, tpos = "static", pos
            # Indic text -> shaped PNG sprite (drawtext can't shape Telugu etc.)
            pre, flt = text_layer(tkind, it["text"], tpos, out.parent / ".text_sprites", f"ad{i}")
            filters.extend(pre)
            filters.append(f"[{cur}]{flt}:{win}[{nxt}]")
            cur = nxt
            step += 1
        elif kind == "image" and it.get("image_path"):
            inputs += ["-loop", "1", "-i", str(it["image_path"])]
            scale = "-1:72" if str(it.get("style") or "banner").strip().lower() == "scorebug" else "320:-1"
            filters.append(f"[{next_idx}:v]scale={scale}[ov{i}]")
            pos = OVERLAY_POSITIONS.get(
                str(it.get("position") or "bottom-right").strip().lower(),
                OVERLAY_POSITIONS["bottom-right"],
            )
            filters.append(f"[{cur}][ov{i}]overlay={pos}:{win}:format=auto[{nxt}]")
            cur = nxt
            step += 1
            next_idx += 1

    if cur != "v":
        # TV-range yuv420p: RGBA overlays (text sprites, PNG ads) otherwise
        # pull newer ffmpeg to full-range output.
        filters.append(f"[{cur}]scale=out_range=tv,format=yuv420p[v]")
    cmd = [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(filters),
        "-map", "[v]", "-map", "0:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-movflags", "+faststart", str(out),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg overlay failed: {r.stderr[-1200:]}")


async def _run_overlay_job(job_id: int, mode: str) -> None:
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job:
            return
        if job.status == "cancelled":
            return
        job.status = "running"
        job.attempts += 1
        await session.commit()
        await _log(session, job, f"Quick overlay ({mode}) started (attempt {job.attempts})")

        result = await session.execute(
            select(Video).where(Video.id == job.video_id).options(selectinload(Video.scenes))
        )
        video = result.scalar_one_or_none()
        if not video or not video.final_url:
            await _fail(session, job, "Generated final.mp4 not found — click Generate Video first", mode, retryable=False)
            return
        channel = await session.get(Channel, video.channel_id)
        storage = get_storage()

        tmpdir = Path(tempfile.mkdtemp(prefix="faceless-overlay-"))
        try:
            if mode == "remove":
                restored = 0
                for kind in ("final", "short"):
                    clean_key = f"videos/{video.id}/{kind}_clean.mp4"
                    current_url = getattr(video, f"{kind}_url")
                    if current_url and storage.exists(clean_key):
                        src = tmpdir / f"{kind}_clean.mp4"
                        storage.get_path(clean_key)
                        _localize(storage, f"/files/{clean_key}", src)
                        with open(src, "rb") as fh:
                            setattr(video, f"{kind}_url", storage.put_file(f"videos/{video.id}/{kind}.mp4", fh, "video/mp4"))
                        restored += 1
                if not restored:
                    await _fail(session, job, "No clean master found — ads were burned in during the full generation; click Generate Video again with overlay off to remove them", mode, retryable=False)
                    return
                await _log(session, job, f"Restored clean master for {restored} file(s)")
            else:  # apply
                items = effective_items(video, channel)
                if not items:
                    await _fail(session, job, "No overlay ads configured on this video or channel", mode, retryable=False)
                    return
                for i, it in enumerate(items):
                    if it.get("kind") == "image" and it.get("image_url"):
                        dest = tmpdir / f"ov_{i}.png"
                        _localize(storage, it["image_url"], dest)
                        it["image_path"] = str(dest)
                items = [it for it in items if it.get("kind") != "image" or it.get("image_path")]
                if not items:
                    await _fail(session, job, "Overlay images could not be loaded", mode, retryable=False)
                    return

                for kind in ("final", "short"):
                    current_url = getattr(video, f"{kind}_url")
                    if not current_url:
                        continue
                    clean_key = f"videos/{video.id}/{kind}_clean.mp4"
                    if storage.exists(clean_key):
                        clean_src = tmpdir / f"{kind}_clean.mp4"
                        _localize(storage, f"/files/{clean_key}", clean_src)
                    elif video.clean_master_ready:
                        # Current final is known-clean (full render without ads):
                        # back it up as the clean master, then apply from it.
                        clean_src = tmpdir / f"{kind}_in.mp4"
                        _localize(storage, current_url, clean_src)
                        with open(clean_src, "rb") as fh:
                            storage.put_file(clean_key, fh, "video/mp4")
                        await _log(session, job, f"Saved clean master: {clean_key}")
                    else:
                        await _fail(
                            session, job,
                            "No clean master yet — this video was generated with earlier code/ads baked in. "
                            "Do one full Generate Video (this saves a clean master), then quick-apply ads safely.",
                            mode, retryable=False,
                        )
                        return
                    out = tmpdir / f"{kind}_out.mp4"
                    _apply_overlays(clean_src, out, items)
                    with open(out, "rb") as fh:
                        setattr(video, f"{kind}_url", storage.put_file(f"videos/{video.id}/{kind}.mp4", fh, "video/mp4"))
                    await _log(session, job, f"{kind}.mp4 ads applied")

            if mode == "apply":
                video.clean_master_ready = True
            job.status = "done"
            job.finished_at = datetime.now(timezone.utc)
            await _log(session, job, f"Done — ads {mode}ed quickly (without regenerating the whole video)")
            await session.commit()
        except Exception as e:
            await _fail(session, job, str(e), mode)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
