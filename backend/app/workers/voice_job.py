"""Voice job worker — TTS narration per scene (Phase 1 milestone 4).

Covers both triggers: POST /videos/{id}/voice (all scenes missing audio)
and POST /scenes/{id}/voice (that scene's audio is nulled first, then this
job re-voices every scene still missing audio).
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.db import AsyncSessionLocal
from app.models import Channel, Job, Scene, Video
from app.services.sarvam_tts import synthesize, wav_duration
from app.storage import get_storage

MAX_ATTEMPTS = 3  # 1 initial try + 2 retries (per SPEC)


def run_voice_job(job_id: int) -> None:
    asyncio.run(_run_voice_job(job_id))


async def _log(session, job: Job, msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    job.log = ((job.log or "") + f"\n[{ts}] {msg}").strip()
    await session.commit()


def _requeue(job_id: int) -> None:
    import redis
    from rq import Queue

    conn = redis.from_url(settings.REDIS_URL)
    Queue("default", connection=conn).enqueue(
        "app.workers.voice_job.run_voice_job",
        job_id,
        job_timeout=30 * 60,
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


async def _run_voice_job(job_id: int) -> None:
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job:
            return
        job.status = "running"
        job.attempts += 1
        await session.commit()
        await _log(session, job, f"Voice job started (attempt {job.attempts})")

        result = await session.execute(
            select(Video).where(Video.id == job.video_id).options(selectinload(Video.scenes))
        )
        video = result.scalar_one_or_none()
        if not video:
            await _fail(session, job, None, "Video not found", retryable=False)
            return
        channel = await session.get(Channel, video.channel_id)
        if not channel:
            await _fail(session, job, video, "Channel not found", retryable=False)
            return

        try:
            if channel.tts_provider != "sarvam":
                raise NotImplementedError(
                    f"TTS provider '{channel.tts_provider}' is not implemented yet "
                    "(ElevenLabs is a later phase)"
                )

            targets = [
                s for s in video.scenes if not s.audio_url and s.narration.strip()
            ]
            video.status = "voicing"
            await session.commit()
            await _log(
                session,
                job,
                f"Voicing {len(targets)} scene(s) via Sarvam "
                f"(lang={channel.language}, model={channel.tts_model or settings.SARVAM_MODEL}, "
                f"voice={channel.voice_id or 'default'}, pace={channel.tts_pace or 1.0})",
            )

            storage = get_storage()
            for scene in targets:
                wav = await synthesize(
                    scene.narration,
                    language=channel.language,
                    voice_id=channel.voice_id,
                    model=channel.tts_model or None,
                    pace=channel.tts_pace or 1.0,
                )
                key = f"videos/{video.id}/audio/{scene.order:03d}.wav"
                scene.audio_url = storage.put_bytes(key, wav, "audio/wav")
                scene.audio_duration = wav_duration(wav)
                await session.commit()
                await _log(
                    session,
                    job,
                    f"Scene {scene.order}: saved {key} ({scene.audio_duration:.1f}s)",
                )

            video.status = "voiced"
            job.status = "done"
            job.finished_at = datetime.now(timezone.utc)
            await _log(session, job, f"Done — {len(targets)} scene(s) voiced")
            await session.commit()
        except NotImplementedError as e:
            await _fail(session, job, video, str(e), retryable=False)
        except Exception as e:
            await _fail(session, job, video, str(e))
