"""Scenes router."""
from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..models import Scene
from ..schemas import SceneOut
from ..services.elevenlabs_tts import clean_voice_id, tts_model_ok
from ..storage import R2Storage, get_storage
from ..queue import enqueue_job

router = APIRouter(prefix="/scenes", tags=["scenes"])


@router.patch("/{scene_id}", response_model=SceneOut)
async def patch_scene(scene_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    s = await db.get(Scene, scene_id)
    if not s:
        raise HTTPException(status_code=404, detail="Scene not found")
    if "visual_kind" in payload and payload["visual_kind"] not in (None, "", "image", "video", "gif"):
        raise HTTPException(status_code=400, detail="visual_kind must be 'image', 'video' or 'gif'")
    if "tts_model" in payload and not tts_model_ok(payload["tts_model"]):
        raise HTTPException(status_code=400, detail="tts_model must be 'bulbul:v3', 'bulbul:v4-flash' or 'elevenlabs:<model>'")
    if "tts_pace" in payload and payload["tts_pace"] is not None:
        try:
            payload["tts_pace"] = max(0.5, min(2.0, float(payload["tts_pace"])))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="tts_pace must be a number")
    if "voice_id" in payload and payload["voice_id"]:
        model = payload["tts_model"] if "tts_model" in payload else s.tts_model
        try:
            payload["voice_id"] = clean_voice_id(payload["voice_id"], model)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    if "visual_beats" in payload and payload["visual_beats"] is not None:
        if not isinstance(payload["visual_beats"], str) or len(payload["visual_beats"]) > 20000:
            raise HTTPException(status_code=400, detail="visual_beats must be a JSON string (max 20000 chars)")
    for field in ("narration", "visual_prompt", "motion", "visual_kind", "voice_id", "tts_model", "tts_pace", "visual_beats"):
        if field in payload:
            setattr(s, field, payload[field])
    await db.commit()
    await db.refresh(s)
    return s


@router.delete("/{scene_id}", status_code=204)
async def delete_scene(scene_id: int, db: AsyncSession = Depends(get_db)):
    """Remove a scene, delete its stored media, and renumber following scenes."""
    s = await db.get(Scene, scene_id)
    if not s:
        raise HTTPException(status_code=404, detail="Scene not found")
    video_id, order = s.video_id, s.order
    storage = get_storage()
    # Only delete media this scene owns alone: never the channel's recorded
    # clips, the lesson's pictures, or a file another scene still uses
    # (full-screen picture scenes share one picture).
    others = (await db.execute(
        select(Scene.audio_url, Scene.visual_url).where(Scene.video_id == video_id, Scene.id != s.id)
    )).all()
    in_use = {u for row in others for u in row if u}
    for url in (s.audio_url, s.visual_url):
        if url and url not in in_use:
            key = url.split("/files/", 1)[-1] if "/files/" in url else url.lstrip("/")
            if not key.startswith(f"videos/{video_id}/") or "/pics/" in key:
                continue
            try:
                storage.delete(key)
            except Exception:
                pass
    await db.delete(s)
    result = await db.execute(
        select(Scene).where(Scene.video_id == video_id, Scene.order > order).order_by(Scene.order)
    )
    for nxt in result.scalars().all():
        nxt.order -= 1
    await db.commit()
    return None


@router.post("/{scene_id}/visual", response_model=SceneOut)
async def upload_visual(scene_id: int, file: UploadFile = File(...), db: AsyncSession = Depends(get_db)):
    s = await db.get(Scene, scene_id)
    if not s:
        raise HTTPException(status_code=404, detail="Scene not found")

    storage = get_storage()
    ext = Path(file.filename).suffix.lower()
    # Unique per upload: a reused URL would make browsers show the cached old visual.
    key = f"videos/{s.video_id}/visuals/{s.order:03d}_{uuid.uuid4().hex[:8]}{ext}"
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
    if s.motion == "host":
        raise HTTPException(status_code=400, detail="This scene is your recorded clip — replace it in Channel settings")
    # Null this scene's audio so the voice job regenerates exactly it
    # (worker voices every scene missing audio).
    s.audio_url = None
    s.audio_duration = None
    await db.commit()
    job_id = await enqueue_job(s.video_id, "voice", scene_id=s.id)
    return {"job_id": job_id, "status": "queued"}


@router.post("/{scene_id}/fetch-visual", status_code=202)
async def fetch_scene_visual(scene_id: int, db: AsyncSession = Depends(get_db)):
    """Queue a stock-photo fetch for just this scene (clears its visual first)."""
    s = await db.get(Scene, scene_id)
    if not s:
        raise HTTPException(status_code=404, detail="Scene not found")
    if s.motion == "host":
        raise HTTPException(status_code=400, detail="This scene is your recorded clip — replace it in Channel settings")
    s.visual_url = None
    s.visual_type = None
    await db.commit()
    job_id = await enqueue_job(s.video_id, "slides" if s.slide else "visual", scene_id=s.id)
    return {"job_id": job_id, "status": "queued"}


@router.post("/{scene_id}/generate-visual", status_code=202)
async def generate_scene_visual(scene_id: int, db: AsyncSession = Depends(get_db)):
    """Queue AI generation for just this scene (per its visual_kind)."""
    s = await db.get(Scene, scene_id)
    if not s:
        raise HTTPException(status_code=404, detail="Scene not found")
    if s.motion == "host":
        raise HTTPException(status_code=400, detail="This scene is your recorded clip — replace it in Channel settings")
    s.visual_url = None
    s.visual_type = None
    await db.commit()
    job_id = await enqueue_job(s.video_id, "slides" if s.slide else "visual_ai", scene_id=s.id)
    return {"job_id": job_id, "status": "queued"}


ALLOWED_VISUAL_EXT = {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".mkv", ".webm", ".m4v"}


@router.post("/{scene_id}/visual-init")
async def visual_init(scene_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Start a visual upload: direct-to-R2 presigned PUT, or multipart fallback."""
    s = await db.get(Scene, scene_id)
    if not s:
        raise HTTPException(status_code=404, detail="Scene not found")
    filename = str(payload.get("filename") or "")
    content_type = str(payload.get("content_type") or "application/octet-stream")
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_VISUAL_EXT:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {ext or '(none)'}")
    key = f"videos/{s.video_id}/visuals/{s.order:03d}_{uuid.uuid4().hex[:8]}{ext}"
    storage = get_storage()
    if isinstance(storage, R2Storage):
        return {"mode": "direct", "key": key, "upload_url": storage.presign_put(key, content_type)}
    return {"mode": "multipart", "key": key}


@router.post("/{scene_id}/visual-confirm", response_model=SceneOut)
async def visual_confirm(scene_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Attach a directly-uploaded visual object to the scene."""
    s = await db.get(Scene, scene_id)
    if not s:
        raise HTTPException(status_code=404, detail="Scene not found")
    key = str(payload.get("key") or "")
    if not key.startswith(f"videos/{s.video_id}/visuals/"):
        raise HTTPException(status_code=400, detail="Invalid upload key")
    storage = get_storage()
    if not storage.exists(key):
        raise HTTPException(status_code=400, detail="Uploaded object not found in storage")
    s.visual_url = storage.get_url(key)
    s.visual_type = "video" if Path(key).suffix.lower() in {".mp4", ".mov", ".mkv", ".webm", ".m4v"} else "image"
    await db.commit()
    await db.refresh(s)
    return s