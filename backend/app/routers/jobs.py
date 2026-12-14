"""Jobs router."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..models import Job, Video
from ..schemas import JobOut

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("/{job_id}/stop", response_model=JobOut)
async def stop_job(job_id: int, db: AsyncSession = Depends(get_db)):
    """Cooperatively cancel a queued/running job.

    Workers check job.status before each scene and abort when it flips to
    "cancelled"; already-finished media stays saved.
    """
    j = await db.get(Job, job_id)
    if not j:
        raise HTTPException(status_code=404, detail="Job not found")
    if j.status in ("queued", "running"):
        j.status = "cancelled"
        j.finished_at = datetime.now(timezone.utc)
        ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
        j.log = ((j.log or "") + f"\n[{ts}] Stop requested by user").strip()
    # Reset the video's transitional status so the UI doesn't keep showing
    # "generating/scripting" forever after a mid-flight stop (the worker may
    # be dead/hung and never reset it itself). Also runs when the job was
    # already cancelled earlier but the video status went stale.
    video = await db.get(Video, j.video_id) if j.video_id else None
    if video is not None:
        if j.type == "render" and video.status == "rendering":
            video.status = "visuals_ready"
        elif j.type == "script" and video.status == "scripting":
            video.status = "draft"
    await db.commit()
    await db.refresh(j)
    return j


@router.get("/{job_id}", response_model=JobOut)
async def get_job(job_id: int, db: AsyncSession = Depends(get_db)):
    j = await db.get(Job, job_id)
    if not j:
        raise HTTPException(status_code=404, detail="Job not found")
    return j