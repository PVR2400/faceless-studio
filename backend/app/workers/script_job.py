"""Script job worker — generates script and scenes via Claude (milestone 3)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from sqlalchemy import delete

from app.config import settings
from app.db import AsyncSessionLocal
from app.models import Channel, Job, Scene, Video
from app.services.claude_client import generate_script

MAX_ATTEMPTS = 3  # 1 initial try + 2 retries (per SPEC)


def run_script_job(job_id: int) -> None:
    """Run the script generation job (sync wrapper for RQ)."""
    asyncio.run(_run_script_job(job_id))


async def _log(session, job: Job, msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    job.log = ((job.log or "") + f"\n[{ts}] {msg}").strip()
    await session.commit()


def _requeue(job_id: int) -> None:
    import redis
    from rq import Queue

    conn = redis.from_url(settings.REDIS_URL)
    Queue("default", connection=conn).enqueue(
        "app.workers.script_job.run_script_job",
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


async def _run_script_job(job_id: int) -> None:
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job:
            return
        job.status = "running"
        job.attempts += 1
        await session.commit()
        await _log(session, job, f"Script job started (attempt {job.attempts})")

        video = await session.get(Video, job.video_id)
        if not video:
            await _fail(session, job, None, "Video not found", retryable=False)
            return
        channel = await session.get(Channel, video.channel_id)
        if not channel:
            await _fail(session, job, video, "Channel not found", retryable=False)
            return

        try:
            video.status = "scripting"
            await session.commit()
            route = settings.ANTHROPIC_BASE_URL.strip() or "api.anthropic.com"
            await _log(
                session,
                job,
                f"Generating script for topic: {video.topic!r} "
                f"(via {route}, model={settings.CLAUDE_MODEL})",
            )

            result = await generate_script(
                topic=video.topic,
                style_prompt=channel.style_prompt or "",
                language=channel.language,
                target_words=video.target_words or 1500,
                style_transcript=channel.style_transcript or "",
                style_image_desc=channel.style_image_desc or "",
            )
            await _log(session, job, f"Claude returned {len(result.scenes)} scenes; saving…")

            # Replace any previous scenes (idempotent re-runs)
            await session.execute(delete(Scene).where(Scene.video_id == video.id))
            video.title = result.title
            video.description = result.description
            video.tags = result.tags
            video.script = "\n".join(s.narration for s in result.scenes)
            for i, sc in enumerate(result.scenes):
                session.add(
                    Scene(
                        video_id=video.id,
                        order=i + 1,
                        narration=sc.narration,
                        visual_prompt=sc.visual_prompt,
                        image_keywords=sc.image_keywords,
                        motion=sc.motion,
                    )
                )
            video.status = "scripted"
            job.status = "done"
            job.finished_at = datetime.now(timezone.utc)
            await _log(
                session,
                job,
                f"Done — title: {result.title!r}, {len(result.scenes)} scenes",
            )
            await session.commit()
        except Exception as e:
            await _fail(session, job, video, str(e))
