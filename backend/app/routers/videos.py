"""Videos router."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..db import get_db
from ..models import Job, Scene, Video
from ..schemas import JobOut, SceneOut, VideoCreate, VideoOut
from ..queue import enqueue_job
from ..services.music_gen import generate_track
from ..services.stock import fetch_music_bytes, fetch_music_bytes_by_url
from ..storage import get_storage

AUDIO_EXT = {".mp3", ".wav", ".ogg", ".m4a", ".flac"}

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
    jobs_result = await db.execute(
        select(Job).where(Job.video_id == v.id).order_by(Job.created_at.desc()).limit(5)
    )
    jobs = list(jobs_result.scalars().all())
    return {
        "video": VideoOut.model_validate(v),
        "scenes": [SceneOut.model_validate(s) for s in v.scenes],
        "jobs": [JobOut.model_validate(j) for j in jobs],
    }


@router.patch("/{video_id}", response_model=VideoOut)
async def patch_video(video_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    if "music_volume" in payload and payload["music_volume"] is not None:
        try:
            payload["music_volume"] = max(0.0, min(1.0, float(payload["music_volume"])))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="music_volume must be a number 0..1")
    for field in ("script", "title", "description", "tags", "music_volume"):
        if field in payload:
            new_val = payload[field]
            # Guard: never overwrite a non-empty stored value with a blank
            # (prevents stale-form saves wiping generated content).
            if new_val in ("", [], None) and getattr(v, field):
                continue
            setattr(v, field, new_val)
    await db.commit()
    await db.refresh(v)
    return v


@router.post("/{video_id}/script", status_code=202)
async def script_video(video_id: int, db: AsyncSession = Depends(get_db)):
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    v.status = "scripting"
    await db.commit()
    job_id = await enqueue_job(video_id, "script")
    return {"job_id": job_id, "status": "queued"}


@router.post("/{video_id}/music", response_model=VideoOut)
async def upload_video_music(
    video_id: int, file: UploadFile = File(...), db: AsyncSession = Depends(get_db)
):
    """Upload this video's own background music (overrides the channel default)."""
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in AUDIO_EXT:
        raise HTTPException(status_code=400, detail=f"Unsupported audio type: {ext or '(none)'}")
    storage = get_storage()
    key = f"videos/{v.id}/music{ext}"
    v.music_url = storage.put_bytes(key, await file.read(), file.content_type)
    await db.commit()
    await db.refresh(v)
    return v


@router.post("/{video_id}/fetch-music", response_model=VideoOut)
async def fetch_video_music(video_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Find a royalty-free track by mood keywords as this video's music override."""
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    query = str(payload.get("query") or "documentary background music instrumental").strip()
    try:
        if payload.get("url"):
            got = await fetch_music_bytes_by_url(str(payload["url"]))
        else:
            got = await fetch_music_bytes(query)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)[:300])
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e)[:300])
    if got is None:
        raise HTTPException(status_code=404, detail=f"No royalty-free tracks found for '{query}' — try different keywords")
    data, ext = got
    key = f"videos/{v.id}/music{ext}"
    v.music_url = get_storage().put_bytes(key, data, "audio/mpeg")
    await db.commit()
    await db.refresh(v)
    return v


@router.post("/{video_id}/generate-music", response_model=VideoOut)
async def generate_video_music(video_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Generate an original loopable underscore locally as this video's music."""
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    mood = str(payload.get("query") or payload.get("mood") or "calm documentary")
    try:
        seconds = int(payload.get("seconds") or 60)
    except (TypeError, ValueError):
        seconds = 60
    import asyncio as _asyncio

    data = await _asyncio.to_thread(generate_track, mood, seconds)
    key = f"videos/{v.id}/music.wav"
    v.music_url = get_storage().put_bytes(key, data, "audio/wav")
    await db.commit()
    await db.refresh(v)
    return v


@router.delete("/{video_id}/music", response_model=VideoOut)
async def delete_video_music(video_id: int, db: AsyncSession = Depends(get_db)):
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    v.music_url = None
    await db.commit()
    await db.refresh(v)
    return v


@router.delete("/{video_id}", status_code=204)
async def delete_video(video_id: int, db: AsyncSession = Depends(get_db)):
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    await db.execute(delete(Scene).where(Scene.video_id == video_id))
    await db.execute(delete(Job).where(Job.video_id == video_id))
    await db.delete(v)
    await db.commit()
    return None


@router.post("/{video_id}/scenes-kind")
async def set_all_scenes_kind(video_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Set visual_kind (image|gif|video) on every scene of the video at once."""
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    kind = str(payload.get("visual_kind") or "").strip().lower()
    if kind not in ("image", "gif", "video"):
        raise HTTPException(status_code=400, detail="visual_kind must be 'image', 'gif' or 'video'")
    result = await db.execute(
        update(Scene).where(Scene.video_id == video_id).values(visual_kind=kind)
    )
    await db.commit()
    return {"updated": result.rowcount, "visual_kind": kind}


@router.post("/{video_id}/scenes-voice")
async def set_all_scenes_voice(video_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Set per-scene voice overrides on every scene (nulls = inherit channel voice)."""
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    model = payload.get("tts_model") or None
    if model not in (None, "bulbul:v3", "bulbul:v4-flash"):
        raise HTTPException(status_code=400, detail="tts_model must be 'bulbul:v3' or 'bulbul:v4-flash'")
    pace = payload.get("tts_pace")
    if pace is not None:
        try:
            pace = max(0.5, min(2.0, float(pace)))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="tts_pace must be a number")
    voice_id = (str(payload["voice_id"]).strip().lower() or None) if payload.get("voice_id") else None
    result = await db.execute(
        update(Scene)
        .where(Scene.video_id == video_id)
        .values(voice_id=voice_id, tts_model=model, tts_pace=pace)
    )
    await db.commit()
    return {"updated": result.rowcount, "voice_id": voice_id, "tts_model": model, "tts_pace": pace}


@router.post("/{video_id}/fetch-visuals", status_code=202)
async def fetch_visuals(video_id: int, db: AsyncSession = Depends(get_db)):
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    job_id = await enqueue_job(video_id, "visual")
    return {"job_id": job_id, "status": "queued"}


@router.post("/{video_id}/generate-visuals", status_code=202)
async def generate_visuals(video_id: int, db: AsyncSession = Depends(get_db)):
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    job_id = await enqueue_job(video_id, "visual_ai")
    return {"job_id": job_id, "status": "queued"}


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