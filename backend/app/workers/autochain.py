"""Auto-make chain for web series episodes: script -> voice -> slides -> render.

An episode created with "auto_make" in its lesson JSON goes through every step
by itself after one click; the user reviews the finished video before
scheduling it. Other videos are never chained.
"""
from __future__ import annotations

import json

NEXT = {"script": "voice", "voice": "slides", "slides": "render"}


def wants_chain(video) -> bool:
    try:
        return bool(video is not None and video.kind == "lesson" and video.lesson
                    and json.loads(video.lesson).get("auto_make") is True)
    except Exception:
        return False


async def chain_next(video, stage: str, log=None) -> int | None:
    """Queue the step after `stage` when the video is auto-made. Returns the job id."""
    nxt = NEXT.get(stage)
    if not nxt or not wants_chain(video):
        return None
    from app.queue import enqueue_job

    job_id = await enqueue_job(video.id, nxt)
    if log is not None:
        await log(f"Auto-make: queued the {nxt} step (job {job_id})")
    return job_id
