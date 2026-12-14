"""Shot splitter router: upload/YouTube -> Part-01..N clips (background job)."""
from __future__ import annotations

import json
import shutil
import tempfile
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..db import get_db
from ..models import Job, Video
from ..queue import enqueue_job
from ..storage import get_storage

router = APIRouter(prefix="/shots", tags=["shots"])

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi", ".ts", ".wmv", ".flv", ".mpg", ".mpeg"}


def _validate_count(count: int) -> int:
    if not isinstance(count, int) or count < 1 or count > 100:
        raise HTTPException(status_code=400, detail="Shot count must be between 1 and 100")
    return count


@router.post("/from-url", status_code=202)
async def shots_from_url(payload: dict):
    url = str(payload.get("url") or "").strip()
    if "youtube.com" not in url and "youtu.be" not in url:
        raise HTTPException(status_code=400, detail="Only YouTube URLs are supported here")
    raw_count = payload.get("count", 10)
    try:
        count = _validate_count(int(raw_count))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Shot count must be a number between 1 and 100")
    job_id = await enqueue_job(
        None, "shots", arg=json.dumps({"kind": "url", "url": url, "count": count})
    )
    return {"job_id": job_id, "status": "queued", "count": count}


@router.post("/from-upload", status_code=202)
async def shots_from_upload(file: UploadFile = File(...), count: int = Form(10)):
    count = _validate_count(count)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in VIDEO_EXT:
        raise HTTPException(status_code=400, detail=f"Unsupported video type: {ext or '(none)'}")
    key = f"shots/uploads/{uuid.uuid4().hex[:12]}{ext}"
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
    try:
        with open(tmp.name, "wb") as out:
            shutil.copyfileobj(file.file, out)
        with open(tmp.name, "rb") as fh:
            get_storage().put_file(key, fh, file.content_type or "video/mp4")
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    job_id = await enqueue_job(
        None,
        "shots",
        arg=json.dumps(
            {"kind": "upload", "key": key, "filename": file.filename, "count": count}
        ),
    )
    return {"job_id": job_id, "status": "queued", "count": count}


def _load_manifest(job_id: int) -> dict | None:
    storage = get_storage()
    key = f"shots/{job_id}/manifest.json"
    if not storage.exists(key):
        return None
    try:
        return json.loads(storage.read_bytes(key).decode("utf-8"))
    except Exception:
        return None


@router.get("/{job_id}")
async def get_shot_job(job_id: int, db: AsyncSession = Depends(get_db)):
    job = await db.get(Job, job_id)
    if not job or job.type != "shots":
        raise HTTPException(status_code=404, detail="Shot job not found")
    manifest = _load_manifest(job_id) if job.status == "done" else None
    return {
        "job_id": job.id,
        "status": job.status,
        "progress": job.progress,
        "attempts": job.attempts,
        "error": job.error,
        "log": (job.log or "")[-2000:],
        "manifest": manifest,
    }


@router.post("/{job_id}/assign")
async def assign_shots(job_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Assign Part-01..N (in order) to the target video's scenes without visuals."""
    job = await db.get(Job, job_id)
    if not job or job.type != "shots":
        raise HTTPException(status_code=404, detail="Shot job not found")
    manifest = _load_manifest(job_id)
    if not manifest or not manifest.get("parts"):
        raise HTTPException(status_code=409, detail="Parts are not ready yet — wait for the split to finish")
    video_id = int(payload.get("video_id") or 0)
    result = await db.execute(
        select(Video).where(Video.id == video_id).options(selectinload(Video.scenes))
    )
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    storage = get_storage()
    empty_scenes = [s for s in sorted(video.scenes, key=lambda s: s.order) if not s.visual_url]
    assigned = 0
    for scene, part in zip(empty_scenes, manifest["parts"]):
        scene.visual_url = storage.get_url(part["key"])
        scene.visual_type = "video"
        assigned += 1
    await db.commit()
    remaining_parts = len(manifest["parts"]) - assigned
    still_empty = len(empty_scenes) - assigned
    return {
        "assigned": assigned,
        "remaining_parts": remaining_parts,
        "scenes_still_without_visual": still_empty,
    }
