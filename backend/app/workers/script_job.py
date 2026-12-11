"""Script job worker — generates script and scenes via Claude."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime

from app.db import AsyncSessionLocal
from app.models import Job, Scene, Video


def run_script_job(job_id: int) -> None:
    """Run the script generation job (sync wrapper for RQ)."""
    asyncio.run(_run_script_job(job_id))


async def _run_script_job(job_id: int) -> None:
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

            video.status = "scripting"
            await session.commit()

            # TODO: call claude_client.generate_script()
            # For milestone 1, this is a stub.
            log = [
                f"{datetime.utcnow().isoformat()} Script job started for video {video.id}"
            ]

            # Placeholder: create empty scenes
            job.log = "\n".join(log)
            job.status = "done"
            job.finished_at = datetime.utcnow()
            video.status = "scripted"
            await session.commit()

        except Exception as e:
            job.status = "failed"
            job.error = str(e)
            job.finished_at = datetime.utcnow()
            video.status = "failed"
            await session.commit()