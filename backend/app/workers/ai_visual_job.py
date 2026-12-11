"""AI visual job worker — generates scene visuals via fal.ai (milestone 5.5).

Per scene, generation kind comes from scene.visual_kind ("image" default,
"video" for short AI clips). Stock fetching remains the free path
(visual_job); this job is the paid, prompt-accurate path.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.db import AsyncSessionLocal
from app.models import Job, Video
from app.services.fal_ai import generate_image, generate_video
from app.storage import get_storage

MAX_ATTEMPTS = 3  # 1 initial try + 2 retries (per SPEC)


def run_ai_visual_job(job_id: int) -> None:
    asyncio.run(_run_ai_visual_job(job_id))


async def _log(session, job: Job, msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    job.log = ((job.log or "") + f"\n[{ts}] {msg}").strip()
    await session.commit()


def _requeue(job_id: int) -> None:
    import redis
    from rq import Queue

    conn = redis.from_url(settings.REDIS_URL)
    Queue("default", connection=conn).enqueue(
        "app.workers.ai_visual_job.run_ai_visual_job",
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
        await _log(session, job, f"Failed: {error}")
        await session.commit()


async def _run_ai_visual_job(job_id: int) -> None:
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job:
            return
        job.status = "running"
        job.attempts += 1
        await session.commit()
        await _log(session, job, f"AI visual job started (attempt {job.attempts})")

        if not settings.FAL_API_KEY:
            video = await session.get(Video, job.video_id)
            await _fail(session, job, video, "FAL_API_KEY is not set", retryable=False)
            return

        result = await session.execute(
            select(Video).where(Video.id == job.video_id).options(selectinload(Video.scenes))
        )
        video = result.scalar_one_or_none()
        if not video:
            await _fail(session, job, None, "Video not found", retryable=False)
            return

        try:
            targets = [s for s in video.scenes if not s.visual_url]
            await _log(session, job, f"Generating {len(targets)} visual(s) via fal.ai…")
            storage = get_storage()
            generated = 0
            failures: list[str] = []

            for scene in targets:
                prompt = (
                    scene.visual_prompt or scene.image_keywords or video.topic or ""
                ).strip()
                if not prompt:
                    failures.append(f"scene {scene.order}: no visual prompt")
                    continue
                kind = (scene.visual_kind or "image").strip().lower()
                if kind not in ("image", "video"):
                    kind = "image"
                await _log(session, job, f"Scene {scene.order}: generating {kind}…")
                if kind == "video":
                    data, ext = await generate_video(prompt)
                    content_type = "video/mp4"
                else:
                    data, ext = await generate_image(prompt)
                    content_type = "image/jpeg"
                key = f"videos/{video.id}/visuals/{scene.order:03d}{ext}"
                scene.visual_url = storage.put_bytes(key, data, content_type)
                scene.visual_type = kind
                await session.commit()
                generated += 1
                await _log(session, job, f"Scene {scene.order}: saved {key}")

            for f in failures:
                await _log(session, job, f"Skipped {f}")

            if targets and generated == 0:
                await _fail(
                    session, job, video,
                    "No AI visuals generated. " + "; ".join(failures[:3]),
                    retryable=False,
                )
                return

            all_have = all(s.visual_url for s in video.scenes)
            if all_have and video.status not in ("rendered", "rendering"):
                video.status = "visuals_ready"
            job.status = "done"
            job.finished_at = datetime.now(timezone.utc)
            await _log(
                session, job,
                f"Done — generated {generated}/{len(targets)} visuals"
                + (", all scenes have visuals" if all_have else ""),
            )
            await session.commit()
        except Exception as e:
            await _fail(session, job, video, str(e))
