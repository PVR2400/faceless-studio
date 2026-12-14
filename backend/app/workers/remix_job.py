"""Quick music remix worker (no full re-render).

Rebuilds ONLY the audio track: concatenates the stored per-scene voice
files (with the same 0.35s tail the renderer used), mixes the resolved
background track (video override -> channel default) looped + sidechain-
ducked underneath, loudness-normalizes, and muxes it onto copies of the
existing final/short MP4s (video stream copied — no re-encode).
Mode "remove" rebuilds the voice-only mix the same fast way.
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
from app.storage import get_storage
from app.workers.render_job import _key_from_url, _localize

MAX_ATTEMPTS = 3
TAIL = 0.35


def run_remix_job(job_id: int, mode: str = "add") -> None:
    asyncio.run(_run_remix_job(job_id, (mode or "add").strip().lower()))


async def _log(session, job: Job, msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    job.log = ((job.log or "") + f"\n[{ts}] {msg}").strip()
    await session.commit()


def _requeue(job_id: int, mode: str) -> None:
    import redis
    from rq import Queue

    conn = redis.from_url(settings.REDIS_URL)
    Queue("default", connection=conn).enqueue(
        "app.workers.remix_job.run_remix_job",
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


def _mux(
    video_in: Path,
    out: Path,
    scene_files: list[Path],
    music_file: Path | None,
    music_volume: float,
    trim_seconds: float | None = None,
) -> None:
    """Mux a rebuilt soundtrack onto a copy of video_in (video stream copied)."""
    inputs: list[str] = ["-i", str(video_in)]
    for f in scene_files:
        inputs += ["-i", str(f)]
    music_idx = None
    if music_file:
        music_idx = len(scene_files) + 1
        inputs += ["-stream_loop", "-1", "-i", str(music_file)]

    parts: list[str] = []
    labels = []
    for i in range(len(scene_files)):
        parts.append(f"[{i + 1}:a]apad=pad_dur={TAIL}[a{i}]")
        labels.append(f"[a{i}]")
    parts.append("".join(labels) + f"concat=n={len(scene_files)}:v=0:a=1[voice]")

    if music_file:
        parts.append(f"[{music_idx}:a]aformat=channel_layouts=stereo[m]")
        parts.append("[voice]asplit=2[vkey][vmain]")
        parts.append(
            "[m][vkey]sidechaincompress=threshold=0.07:ratio=4:attack=20:release=400[duckraw]"
        )
        parts.append(f"[duckraw]volume={music_volume}[duck]")
        chain = "[vmain][duck]amix=inputs=2:duration=first:normalize=0"
    else:
        chain = "[voice]"

    # Append filters: comma-separate only when following another filter
    # (a leading comma after a bare label would be an empty filter).
    suffixes = []
    if trim_seconds:
        suffixes.append(f"atrim=0:{trim_seconds}")
    suffixes.append("loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    chain += "".join(f",{s}" if not chain.endswith("[voice]") or not s.startswith("loudnorm") else s for s in suffixes) if music_file else suffixes[0] + "".join(f",{s}" for s in suffixes[1:])
    parts.append(chain)

    cmd = [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(parts),
        "-map", "0:v", "-map", "[a]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart", "-shortest", str(out),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1200)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg remix failed: {r.stderr[-1200:]}")


async def _run_remix_job(job_id: int, mode: str) -> None:
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job:
            return
        if job.status == "cancelled":
            return
        job.status = "running"
        job.attempts += 1
        await session.commit()
        await _log(session, job, f"Quick remix ({mode}) started (attempt {job.attempts})")

        result = await session.execute(
            select(Video).where(Video.id == job.video_id).options(selectinload(Video.scenes))
        )
        video = result.scalar_one_or_none()
        if not video or not video.final_url:
            await _fail(session, job, "Generated final.mp4 not found — click Generate Video first", mode, retryable=False)
            return

        channel = await session.get(Channel, video.channel_id)
        music_url = video.music_url or (channel.music_url if channel else None)
        if video.music_enabled is False:
            music_url = None
        if mode == "add" and not music_url:
            await _fail(session, job, "No music track set on this video or channel", mode, retryable=False)
            return
        volume = video.music_volume if video.music_volume is not None else 0.22

        scenes = sorted(video.scenes, key=lambda s: s.order)
        if not scenes or any(not s.audio_url for s in scenes):
            await _fail(session, job, "Some scenes have no voice audio to remix", mode, retryable=False)
            return

        tmpdir = Path(tempfile.mkdtemp(prefix="faceless-remix-"))
        try:
            storage = get_storage()
            scene_files: list[Path] = []
            for s in scenes:
                ext = Path(_key_from_url(s.audio_url)).suffix or ".wav"
                dest = tmpdir / "audio" / f"{s.order:03d}{ext}"
                _localize(storage, s.audio_url, dest)
                scene_files.append(dest)

            music_file = None
            if mode == "add" and music_url:
                ext = Path(_key_from_url(music_url)).suffix or ".mp3"
                music_file = tmpdir / f"music{ext}"
                _localize(storage, music_url, music_file)
                await _log(session, job, f"Music: {music_url} (volume {volume})")

            final_in = tmpdir / "final_in.mp4"
            _localize(storage, video.final_url, final_in)
            final_out = tmpdir / "final_out.mp4"
            _mux(final_in, final_out, scene_files, music_file, volume)
            with open(final_out, "rb") as fh:
                video.final_url = storage.put_file(f"videos/{video.id}/final.mp4", fh, "video/mp4")
            await _log(session, job, "final.mp4 soundtrack replaced")

            if video.short_url:
                short_in = tmpdir / "short_in.mp4"
                _localize(storage, video.short_url, short_in)
                short_out = tmpdir / "short_out.mp4"
                _mux(short_in, short_out, scene_files, music_file, volume, trim_seconds=55)
                with open(short_out, "rb") as fh:
                    video.short_url = storage.put_file(f"videos/{video.id}/short.mp4", fh, "video/mp4")
                await _log(session, job, "short.mp4 soundtrack replaced")

            job.status = "done"
            job.finished_at = datetime.now(timezone.utc)
            await _log(session, job, f"Done — music {'added' if mode == 'add' else 'removed'} without regenerating the whole video")
            await session.commit()
        except Exception as e:
            await _fail(session, job, str(e), mode)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
