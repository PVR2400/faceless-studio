"""Queue helpers for enqueuing jobs via RQ."""
from __future__ import annotations

from datetime import datetime

import redis
from rq import Queue

from .config import settings
from .db import AsyncSessionLocal
from .models import Job


def _get_queue(queue_name: str = "default") -> Queue:
    r = redis.from_url(settings.REDIS_URL)
    return Queue(queue_name, connection=r)


async def enqueue_job(video_id: int | None, job_type: str, scene_id: int | None = None, arg=None) -> int:
    """Persist a Job row and enqueue it on the RQ queue. Returns job id.

    scene_id scopes per-scene jobs (voice/visual/visual_ai re-runs) so they
    only process that one scene instead of every scene missing media.
    """
    async with AsyncSessionLocal() as session:
        job_row = Job(
            video_id=video_id,
            type=job_type,
            status="queued",
        )
        session.add(job_row)
        await session.commit()
        await session.refresh(job_row)
        job_id = job_row.id

    q = _get_queue()
    func_map = {
        "script": "app.workers.script_job.run_script_job",
        "voice": "app.workers.voice_job.run_voice_job",
        "visual": "app.workers.visual_job.run_visual_job",
        "visual_ai": "app.workers.ai_visual_job.run_ai_visual_job",
        "render": "app.workers.render_job.run_render_job",
        "remix": "app.workers.remix_job.run_remix_job",
        "overlay": "app.workers.overlay_job.run_overlay_job",
        "shots": "app.workers.shot_job.run_shot_job",
        "publish": "app.workers.publish_job.run_publish_job",
        "slides": "app.workers.slide_job.run_slide_job",
        "qbank": "app.workers.qbank_job.run_qbank_job",
        "fshorts": "app.workers.fact_shorts_job.run_fact_shorts_job",
        "series": "app.workers.series_job.run_series_job",
        "movie": "app.workers.series_job.run_movie_job",
    }
    func = func_map.get(job_type)
    if not func:
        raise ValueError(f"Unknown job type: {job_type}")

    # slides: web series talking clips can take a while (many Replicate runs).
    timeout = 4 * 60 * 60 if job_type in ("movie", "slides") else 60 * 60 if job_type in ("visual_ai", "render", "shots", "publish", "fshorts", "series") else 30 * 60
    if arg is not None:
        args = (job_id, arg)
    elif scene_id is not None:
        args = (job_id, scene_id)
    else:
        args = (job_id,)
    q.enqueue(func, *args, job_timeout=timeout, result_ttl=24 * 3600)
    return job_id