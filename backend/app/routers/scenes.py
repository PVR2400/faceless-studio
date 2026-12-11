"""Scenes router."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..models import Scene
from ..schemas import SceneOut
from ..storage import get_storage
from ..queue import enqueue_job

router = APIRouter(prefix="/scenes", tags=["scenes"])


@router.patch("/{scene_id}", response_model=SceneOut)
async def patch_scene(scene_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    s = await db.get(Scene, scene_id)
    if not s:
        raise HTTPException(status_code=404, detail="Scene not found")
    for field in ("narration", "visual_prompt", "motion"):
        if field in payload:
            setattr(s, field, payload[field])
    await db.commit()
    await db.refresh(s)
    return s


@router.post("/{scene_id}/visual", response_model=SceneOut)
async def upload_visual(scene_id: int, file: UploadFile = File(...), db: AsyncSession = Depends(get_db)):
    s = await db.get(Scene, scene_id)
    if not s:
        raise HTTPException(status_code=404, detail="Scene not found")

    storage = get_storage()
    ext = Path(file.filename).suffix.lower()
    key = f"videos/{s.video_id}/visuals/{scene_id:03d}{ext}"
    content = await file.read()
    url = storage.put_bytes(key, content, content_type=file.content_type)

    s.visual_url = url
    s.visual_type = "video" if ext in {".mp4", ".mov", ".mkv", ".webm", ".m4v"} else "image"
    await db.commit()
    await db.refresh(s)
    return s


@router.post("/{scene_id}/voice", status_code=202)
async def voice_scene(scene_id: int, db: AsyncSession = Depends(get_db)):
    s = await db.get(Scene, scene_id)
    if not s:
        raise HTTPException(status_code=404, detail="Scene not found")
    # Null this scene's audio so the voice job regenerates exactly it
    # (worker voices every scene missing audio).
    s.audio_url = None
    s.audio_duration = None
    await db.commit()
    job_id = await enqueue_job(s.video_id, "voice")
    return {"job_id": job_id, "status": "queued"}