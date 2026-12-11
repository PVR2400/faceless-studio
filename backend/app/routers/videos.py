"""Videos router."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..db import get_db
from ..models import Scene, Video
from ..schemas import SceneOut, VideoCreate, VideoOut
from ..queue import enqueue_job

router = APIRouter(prefix="/videos", tags=["videos"])


@router.post("", response_model=VideoOut, status_code=201)
async def create_video(payload: VideoCreate, db: AsyncSession = Depends(get_db)):
    v = Video(
        channel_id=payload.channel_id,
        topic=payload.topic,
        target_words=payload.target_words,
    )
    db.add(v)
    await db.commit()
    await db.refresh(v)
    # Queue script job
    await enqueue_job(v.id, "script")
    return v


@router.get("", response_model=list[VideoOut])
async def list_videos(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Video).order_by(Video.created_at.desc()))
    return list(result.scalars().all())


@router.get("/{video_id}", response_model=dict)
async def get_video(video_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Video).where(Video.id == video_id).options(selectinload(Video.scenes))
    )
    v = result.scalar_one_or_none()
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    return {
        "video": VideoOut.model_validate(v),
        "scenes": [SceneOut.model_validate(s) for s in v.scenes],
    }


@router.post("/{video_id}/voice", status_code=202)
async def voice_video(video_id: int, db: AsyncSession = Depends(get_db)):
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    job_id = await enqueue_job(video_id, "voice")
    return {"job_id": job_id, "status": "queued"}


@router.post("/{video_id}/render", status_code=202)
async def render_video(video_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Video).where(Video.id == video_id).options(selectinload(Video.scenes))
    )
    v = result.scalar_one_or_none()
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")

    # Refuse if any scene lacks audio or visual
    for s in v.scenes:
        if not s.audio_url or not s.visual_url:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Scene {s.id} missing audio or visual",
            )

    job_id = await enqueue_job(video_id, "render")
    return {"job_id": job_id, "status": "queued"}