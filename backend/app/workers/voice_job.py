"""Voice job worker — TTS narration via Sarvam."""
from __future__ import annotations

import asyncio
from datetime import datetime

from app.db import AsyncSessionLocal
from app.models import Job, Scene, Video


def run_voice_job(job_id: int) -> None:
    asyncio.run(_run_voice_job(job_id))


async def _run_voice_job(job_id: int) -> None:
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job:
            return
        job.status = "running"
        await session.commit()

        try:
            video = await session.get(Video, job.video_id)
            if not video:
                job.status = "failed"
                job.error = "Video not found"
                await session.commit()
                return

            video.status = "voicing"
            await session.commit()

            # TODO: call sarvam_tts for each scene
            job.log = f"{datetime.utcnow().isoformat()} Voice job (stub)"
            job.status = "done"
            job.finished_at = datetime.utcnow()
            video.status = "voiced"
            await session.commit()

        except Exception as e:
            job.status = "failed"
            job.error = str(e)
            job.finished_at = datetime.utcnow()
            video.status = "failed"
            await session.commit()