"""Render job worker — assembles the final video via FFmpeg (milestone 5).

Builds a temporary project folder in the layout `assemble.py` expects
(scenes.json + audio/ + visuals/), calls `assemble()`, uploads final.mp4
and short.mp4 to storage, and streams a log summary into the job row.
"""
from __future__ import annotations

import asyncio
import contextlib
import io
import json
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.db import AsyncSessionLocal
from app.models import Channel, Job, Video
from app.render.assemble import assemble as assemble_project
from app.render.assemble import make_short
from app.services.overlay import effective_items
from app.storage import LocalStorage, get_storage

MAX_ATTEMPTS = 3  # 1 initial try + 2 retries (per SPEC)


def run_render_job(job_id: int) -> None:
    asyncio.run(_run_render_job(job_id))


async def _log(session, job: Job, msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    job.log = ((job.log or "") + f"\n[{ts}] {msg}").strip()
    await session.commit()


def _requeue(job_id: int) -> None:
    import redis
    from rq import Queue

    conn = redis.from_url(settings.REDIS_URL)
    Queue("default", connection=conn).enqueue(
        "app.workers.render_job.run_render_job",
        job_id,
        job_timeout=60 * 60,
        result_ttl=24 * 3600,
    )


async def _fail(session, job: Job, video: Video | None, error: str, retryable: bool = True) -> None:
    job.error = error
    if retryable and job.attempts < MAX_ATTEMPTS:
        job.status = "queued"
        job.finished_at = None
        await _log(session, job, f"Attempt {job.attempts} failed: {error} — retrying")
        _requeue(job.id)
    else:
        job.status = "failed"
        job.finished_at = datetime.now(timezone.utc)
        if video is not None:
            video.status = "failed"
        await _log(session, job, f"Failed: {error}")
        await session.commit()


def _key_from_url(url: str) -> str:
    return url.split("/files/", 1)[-1] if "/files/" in url else url.lstrip("/")


def _localize(storage, url: str, dest: Path) -> None:
    """Copy/download a stored file into the temp project layout."""
    src = storage.get_path(_key_from_url(url))
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)
    if not isinstance(storage, LocalStorage):
        shutil.rmtree(src.parent, ignore_errors=True)


async def _run_render_job(job_id: int) -> None:
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job:
            return
        if job.status == "cancelled":
            # Stopped before the worker picked it up: reset stale status, don't render.
            video = await session.get(Video, job.video_id)
            if video is not None and video.status == "rendering":
                video.status = "visuals_ready"
                await session.commit()
            return
        job.status = "running"
        job.attempts += 1
        job.progress = 0
        await session.commit()
        await _log(session, job, f"Generate Video job started (attempt {job.attempts})")

        result = await session.execute(
            select(Video).where(Video.id == job.video_id).options(selectinload(Video.scenes))
        )
        video = result.scalar_one_or_none()
        if not video:
            await _fail(session, job, None, "Video not found", retryable=False)
            return

        scenes = sorted(video.scenes, key=lambda s: s.order)
        if not scenes:
            await _fail(session, job, video, "Video has no scenes", retryable=False)
            return
        missing = [s.order for s in scenes if not s.audio_url or not s.visual_url]
        if missing:
            await _fail(
                session, job, video,
                f"Scenes missing audio/visual: {missing}",
                retryable=False,
            )
            return

        tmpdir = Path(tempfile.mkdtemp(prefix="faceless-render-"))
        try:
            video.status = "visuals_ready"
            await session.commit()
            storage = get_storage()
            audio_dir = tmpdir / "audio"
            visual_dir = tmpdir / "visuals"
            entries = []
            for s in scenes:
                a_ext = Path(_key_from_url(s.audio_url)).suffix or ".wav"
                v_ext = Path(_key_from_url(s.visual_url)).suffix or ".png"
                a_name = f"{s.order:03d}{a_ext}"
                v_name = f"{s.order:03d}{v_ext}"
                _localize(storage, s.audio_url, audio_dir / a_name)
                _localize(storage, s.visual_url, visual_dir / v_name)
                entry = {
                    "id": s.order,
                    "visual": f"visuals/{v_name}",
                    "audio": f"audio/{a_name}",
                }
                if s.motion:
                    entry["motion"] = s.motion
                # Sub-visuals: cut to a new image every few seconds within
                # this scene (weighted by narration chunk word counts).
                try:
                    subs = json.loads(s.sub_visuals) if getattr(s, "sub_visuals", None) else []
                except Exception:
                    subs = []
                if isinstance(subs, list) and len(subs) > 1:
                    visual_entries = []
                    ok = True
                    for j, sub in enumerate(subs):
                        url = sub.get("url") if isinstance(sub, dict) else None
                        if not url:
                            ok = False
                            break
                        s_ext = Path(_key_from_url(url)).suffix or v_ext
                        s_name = f"{s.order:03d}_s{j}{s_ext}"
                        _localize(storage, url, visual_dir / s_name)
                        visual_entries.append(
                            {
                                "path": f"visuals/{s_name}",
                                "weight": float(sub.get("words") or 1),
                            }
                        )
                    if ok and len(visual_entries) > 1:
                        entry["visuals"] = visual_entries
                entries.append(entry)
            (tmpdir / "scenes.json").write_text(
                json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8"
            )

            # Background music: per-video override -> channel default -> none.
            # assemble.py loops music.mp3 under the voice with sidechain ducking.
            channel = await session.get(Channel, video.channel_id)
            music_url = video.music_url or (channel.music_url if channel else None)
            if video.music_enabled is False:
                music_url = None
            music_volume = video.music_volume if video.music_volume is not None else 0.22
            if music_url:
                _localize(storage, music_url, tmpdir / "music.mp3")
                await _log(
                    session, job,
                    f"Music: {music_url} (volume {music_volume}) — looped + ducked",
                )
            watermark_text = (channel.watermark_text or "").strip() if channel else ""
            watermark_motion = bool(channel and channel.watermark_type == "motion")
            strip_pct = (channel.strip_watermark_pct or 0.0) if channel else 0.0
            ov_items = effective_items(video, channel)
            for _i, _it in enumerate(ov_items):
                if _it.get("kind") == "image" and _it.get("image_url"):
                    _dest = tmpdir / f"overlay_{_i}.png"
                    _localize(storage, _it["image_url"], _dest)
                    _it["image_path"] = str(_dest)
            ov_items = [
                it for it in ov_items
                if it.get("kind") != "image" or it.get("image_path")
            ]
            if ov_items:
                _total = sum(int(it.get("seconds") or 30) for it in ov_items)
                await _log(
                    session, job,
                    f"Overlay playlist: {len(ov_items)} ad(s), loop {_total}s "
                    f"({', '.join(it['kind'] for it in ov_items)})",
                )
            if strip_pct:
                await _log(session, job, f"Stripping bottom {strip_pct:.0%} from visuals (provider watermarks)")
            if watermark_text:
                await _log(
                    session, job,
                    f"Watermark: {watermark_text!r} ({'motion' if watermark_motion else 'static'})",
                )

            video.status = "rendering"
            await session.commit()
            await _log(session, job, f"Assembling {len(scenes)} scenes with FFmpeg…")

            # Assembly runs in a thread so a poller can persist progress %
            # (scenes are 0-90%, finishing/SHORT encode 95%, done 100%).
            _prog_state = {"done": 0, "total": len(scenes)}

            def _on_progress(done: int, total: int, scene_id=None) -> None:
                _prog_state["done"] = done
                if total:
                    _prog_state["total"] = total

            async def _progress_poller() -> None:
                last_pct = -1
                while True:
                    await asyncio.sleep(2)
                    total = _prog_state["total"] or 1
                    pct = min(90, int(_prog_state["done"] / total * 90))
                    if pct != last_pct:
                        last_pct = pct
                        async with AsyncSessionLocal() as _s:
                            _j = await _s.get(Job, job.id)
                            if _j is not None and _j.status == "running":
                                _j.progress = pct
                                await _s.commit()

            def _assemble_sync():
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    outs = assemble_project(
                        project_dir=str(tmpdir),
                        burn_subs=False,
                        short_seconds=55,
                        crf=21,
                        music_volume=music_volume,
                        watermark_text=watermark_text,
                        watermark_motion=watermark_motion,
                        crop_bottom_pct=strip_pct,
                        overlay_items=ov_items,
                        on_progress=_on_progress,
                    )
                return outs, buf.getvalue()

            _poller = asyncio.create_task(_progress_poller())
            try:
                outputs, _stdout_text = await asyncio.to_thread(_assemble_sync)
            finally:
                _poller.cancel()
                try:
                    await _poller
                except asyncio.CancelledError:
                    pass
            tail = "\n".join(_stdout_text.splitlines()[-30:])
            if tail:
                await _log(session, job, f"ffmpeg output (tail):\n{tail}")
            job.progress = 95
            await session.commit()

            with open(outputs["final"], "rb") as f:
                video.final_url = storage.put_file(
                    f"videos/{video.id}/final.mp4", f, "video/mp4"
                )
            if outputs.get("short"):
                with open(outputs["short"], "rb") as f:
                    video.short_url = storage.put_file(
                        f"videos/{video.id}/short.mp4", f, "video/mp4"
                    )

            # Clean masters: from this render's clean pass when ads were
            # burned in, otherwise the render itself is clean (flag only).
            if outputs.get("clean"):
                with open(outputs["clean"], "rb") as fh:
                    storage.put_file(f"videos/{video.id}/final_clean.mp4", fh, "video/mp4")
                _cs_dir = tmpdir / "cleanshort"
                _cs_dir.mkdir(parents=True, exist_ok=True)
                _cs = make_short(Path(outputs["clean"]), _cs_dir, 55, 21)
                with open(_cs, "rb") as fh:
                    storage.put_file(f"videos/{video.id}/short_clean.mp4", fh, "video/mp4")
                video.clean_master_ready = True
            else:
                for _ck in (f"videos/{video.id}/final_clean.mp4", f"videos/{video.id}/short_clean.mp4"):
                    try:
                        storage.delete(_ck)
                    except Exception:
                        pass
                video.clean_master_ready = True  # this render has no burned ads
            video.status = "rendered"
            job.status = "done"
            job.progress = 100
            job.finished_at = datetime.now(timezone.utc)
            await _log(session, job, "Done — final.mp4 (+ short.mp4) uploaded")
            await session.commit()
        except SystemExit as e:
            # assemble() sys.exits on ffmpeg failure/timeout — catch it here so
            # the DB job gets a real failed/retry status instead of going stale.
            await _fail(session, job, video, f"Render aborted: {e}")
        except Exception as e:
            await _fail(session, job, video, str(e))
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
