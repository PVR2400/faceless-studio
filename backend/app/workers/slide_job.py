"""Slide job worker — renders lesson board slides for scenes (no AI, no cost).

Triggers: the Visuals buttons on a lesson video (all scenes missing a slide)
and per-scene re-render (that scene, always). Each scene stores
{"slide": i, "reveal": k}; the board content lives in video.lesson.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db import AsyncSessionLocal
from app.models import Job, Video
from app.services.lesson_slides import normalize_lesson, render_slide, theme_bg
from app.storage import get_storage


def run_slide_job(job_id: int, scene_id: int | None = None) -> None:
    asyncio.run(_run_slide_job(job_id, scene_id))


async def _log(session, job: Job, msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    job.log = ((job.log or "") + f"\n[{ts}] {msg}").strip()
    await session.commit()


async def _run_slide_job(job_id: int, scene_id: int | None = None) -> None:
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job or job.status == "cancelled":
            return
        job.status = "running"
        job.attempts += 1
        job.progress = 0
        await session.commit()
        await _log(session, job, "Slide job started")

        result = await session.execute(
            select(Video).where(Video.id == job.video_id).options(selectinload(Video.scenes))
        )
        video = result.scalar_one_or_none()
        try:
            if not video or not video.lesson:
                raise ValueError("This video has no lesson slides (create it as a Lesson video)")
            lesson = normalize_lesson(video.lesson)
            scenes = sorted(video.scenes, key=lambda s: s.order)
            if scene_id is not None:
                targets = [s for s in scenes if s.id == scene_id and s.slide]
            else:
                targets = [s for s in scenes if s.slide and not s.visual_url]
            await _log(session, job, f"Rendering {len(targets)} slide(s) · theme {lesson['theme']}"
                                     f" · teacher {lesson['teacher'] or 'off'}…")
            storage = get_storage()
            cache: dict[tuple[int, int], tuple[str, list]] = {}
            bg = theme_bg(lesson)
            done = 0
            for s in targets:
                await session.refresh(job)
                if job.status == "cancelled":
                    await _log(session, job, "Stopped by user — keeping finished slides")
                    job.finished_at = datetime.now(timezone.utc)
                    await session.commit()
                    return
                spec = json.loads(s.slide)
                key = (int(spec.get("slide", 0)), int(spec.get("reveal", 0)))
                if key[0] >= len(lesson["slides"]):
                    await _log(session, job, f"Scene {s.order}: slide {key[0] + 1} not found — skipped")
                    continue
                hit = cache.get(key)
                if hit is None:
                    png, ink = await asyncio.to_thread(render_slide, lesson, key[0], key[1])
                    storage_key = f"videos/{video.id}/slides/{s.order:03d}_{uuid.uuid4().hex[:8]}.png"
                    hit = (storage.put_bytes(storage_key, png, "image/png"), ink)
                    cache[key] = hit
                url, ink = hit
                # Ink boxes drive the handwriting animation at render (whiteboard).
                # The teacher variant rides along so render knows to animate it.
                s.slide = json.dumps({"slide": key[0], "reveal": key[1],
                                      **({"write": ink, "bg": bg} if ink else {}),
                                      **({"teacher": lesson["teacher"]} if lesson["teacher"] else {})})
                s.visual_url = url
                s.visual_type = "image"
                s.sub_visuals = None
                s.motion = "static"
                done += 1
                job.progress = int(done / max(1, len(targets)) * 100)
                await session.commit()
            if all(s.visual_url for s in scenes) and video.status not in ("rendered", "rendering"):
                video.status = "visuals_ready"
            job.status = "done"
            job.finished_at = datetime.now(timezone.utc)
            await _log(session, job, f"Done — {done} slide(s) rendered")
            await session.commit()
        except Exception as e:
            job.status = "failed"
            job.error = str(e)[:2000]
            job.finished_at = datetime.now(timezone.utc)
            await _log(session, job, f"Failed: {e}")
            await session.commit()
