"""Voice job worker — TTS narration per scene (Phase 1 milestone 4).

Covers both triggers: POST /videos/{id}/voice (all scenes missing audio)
and POST /scenes/{id}/voice (that scene's audio is nulled first, then this
job re-voices every scene still missing audio).
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.db import AsyncSessionLocal
from app.services.lesson_slides import video_language
from app.models import Channel, Job, Scene, Video
from app.services.sarvam_tts import synthesize, wav_duration
from app.storage import get_storage

MAX_ATTEMPTS = 3  # 1 initial try + 2 retries (per SPEC)


def run_voice_job(job_id: int, scene_id: int | None = None) -> None:
    asyncio.run(_run_voice_job(job_id, scene_id))


async def _log(session, job: Job, msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    job.log = ((job.log or "") + f"\n[{ts}] {msg}").strip()
    await session.commit()


def _requeue(job_id: int, scene_id: int | None = None) -> None:
    import redis
    from rq import Queue

    conn = redis.from_url(settings.REDIS_URL)
    Queue("default", connection=conn).enqueue(
        "app.workers.voice_job.run_voice_job",
        job_id,
        scene_id,
        job_timeout=30 * 60,
        result_ttl=24 * 3600,
    )


async def _fail(session, job: Job, video: Video | None, error: str, retryable: bool = True, scene_id: int | None = None) -> None:
    job.error = error
    if retryable and job.attempts < MAX_ATTEMPTS:
        job.status = "queued"
        job.finished_at = None
        await _log(session, job, f"Attempt {job.attempts} failed: {error} — retrying")
        _requeue(job.id, scene_id)
    else:
        job.status = "failed"
        job.finished_at = datetime.now(timezone.utc)
        if video is not None:
            video.status = "failed"
        await _log(session, job, f"Failed: {error}")
        await session.commit()


async def _run_voice_job(job_id: int, scene_id: int | None = None) -> None:
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job:
            return
        if job.status == "cancelled":
            return
        job.status = "running"
        job.attempts += 1
        job.progress = 0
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
                s
                for s in video.scenes
                if not s.audio_url
                and s.narration.strip()
                and (scene_id is None or s.id == scene_id)
            ]
            video.status = "voicing"
            await session.commit()
            await _log(
                session,
                job,
                f"Voicing {len(targets)} scene(s) via Sarvam "
                f"(lang={video_language(video, channel.language)}, channel model={channel.tts_model or settings.SARVAM_MODEL}, "
                f"channel voice={channel.voice_id or 'default'}, pace={channel.tts_pace or 1.0}; "
                "per-scene overrides win when set)",
            )

            storage = get_storage()
            # Lessons: a student's lines always use the student voice (the
            # teacher-voice setting applies to every other scene).
            _lesson = None
            if getattr(video, "kind", None) == "lesson" and video.lesson:
                try:
                    from app.services.lesson_slides import normalize_lesson

                    _lesson = normalize_lesson(video.lesson)
                except Exception:
                    _lesson = None
            for _vi, scene in enumerate(targets):
                await session.refresh(job)
                if job.status == "cancelled":
                    await _log(session, job, "Stopped by user — keeping finished scenes")
                    job.finished_at = datetime.now(timezone.utc)
                    await session.commit()
                    return
                # Per-scene voice overrides (multi-speaker) fall back to channel.
                eff_voice = scene.voice_id or channel.voice_id
                eff_model = scene.tts_model or channel.tts_model or None
                eff_pace = scene.tts_pace if scene.tts_pace is not None else (channel.tts_pace or 1.0)
                if _lesson is not None and scene.slide:
                    from app.services.lesson_slides import scene_student, student_voice

                    try:
                        _spec = json.loads(scene.slide)
                    except Exception:
                        _spec = {}
                    if isinstance(_spec, dict) and scene_student(_lesson, _spec):
                        _sv = student_voice(_lesson)
                        eff_voice, eff_model, eff_pace = _sv["id"], _sv["model"], _sv.get("pace", 1.0)
                from app.services import elevenlabs_tts as _el

                if _el.is_elevenlabs(eff_model):
                    # Web series line acted by ElevenLabs: the text with its [audio tags].
                    _text = scene.narration
                    try:
                        _sp = json.loads(scene.slide) if scene.slide else {}
                        _it = _lesson["slides"][int(_sp["slide"])]["items"][int(_sp["reveal"]) - 1]
                        _text = _it.get("tts") or _el.acted_text(scene.narration, _it.get("emotion"))
                    except Exception:
                        pass
                    wav = await _el.synthesize(_text, eff_voice, video_language(video, channel.language), eff_model)
                else:
                    wav = await synthesize(
                        scene.narration,
                        language=video_language(video, channel.language),
                        voice_id=eff_voice,
                        model=eff_model,
                        pace=eff_pace,
                    )
                key = f"videos/{video.id}/audio/{scene.order:03d}.wav"
                scene.audio_url = storage.put_bytes(key, wav, "audio/wav")
                scene.audio_duration = wav_duration(wav)
                job.progress = int((_vi + 1) / max(1, len(targets)) * 100)
                await session.commit()
                await _log(
                    session,
                    job,
                    f"Scene {scene.order}: saved {key} ({scene.audio_duration:.1f}s, "
                    f"voice={eff_voice or 'default'}, model={eff_model or settings.SARVAM_MODEL}, pace={eff_pace})",
                )

            video.status = "voiced"
            job.status = "done"
            job.progress = 100
            job.finished_at = datetime.now(timezone.utc)
            await _log(session, job, f"Done — {len(targets)} scene(s) voiced")
            await session.commit()
            if scene_id is None:
                from app.workers.autochain import chain_next

                await chain_next(video, "voice", lambda m: _log(session, job, m))
        except NotImplementedError as e:
            await _fail(session, job, video, str(e), retryable=False)
        except Exception as e:
            from app.services.elevenlabs_tts import ElevenLabsError
            from app.services.sarvam_tts import SarvamAccountError

            await _fail(session, job, video, str(e), retryable=not isinstance(e, (SarvamAccountError, ElevenLabsError)),
                        scene_id=scene_id)
