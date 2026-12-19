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
from app.services.lesson_slides import (
    item_visual,
    normalize_lesson,
    panel_box,
    render_slide,
    scene_student,
    theme_bg,
)

MAX_PICTURES = 12  # free cartoon pictures per lesson
MAX_PICTURES_FACTS = 18  # facts videos: a picture for nearly every fact


def _key(url: str) -> str:
    return url.split("/files/", 1)[-1] if "/files/" in url else url.lstrip("/")


async def _make_pictures(session, job, video, lesson: dict, storage) -> bool:
    """Generate the free cartoon pictures the lesson asks for (once each)."""
    from app.services.image_gen import generate_image_any
    from app.services.lesson_anim import PICTURE_STYLE

    todo = [(si, ii, it) for si, s in enumerate(lesson["slides"]) for ii, it in enumerate(s["items"])
            if it.get("picture") and not it.get("picture_url")]
    have = sum(1 for s in lesson["slides"] for it in s["items"] if it.get("picture_url"))
    changed = False
    cap = MAX_PICTURES_FACTS if lesson.get("format") == "facts" else MAX_PICTURES
    for si, ii, it in todo[: max(0, cap - have)]:
        try:
            data, provider = await generate_image_any(PICTURE_STYLE + it["picture"])
            key = f"videos/{video.id}/pics/s{si:02d}_i{ii:02d}_{uuid.uuid4().hex[:6]}.png"
            it["picture_url"] = storage.put_bytes(key, data, "image/png")
            changed = True
            await _log(session, job, f"Picture for slide {si + 1}: {it['picture'][:60]!r} ({provider})")
        except Exception as e:
            await _log(session, job, f"Picture skipped for slide {si + 1} ({str(e)[:160]})")
    return changed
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
            if await _make_pictures(session, job, video, lesson, storage):
                video.lesson = json.dumps(lesson, ensure_ascii=False)
                await session.commit()
            assets: dict[str, bytes] = {}
            for sl in lesson["slides"]:
                for it in sl["items"]:
                    if it.get("picture_url") and it["picture_url"] not in assets:
                        try:
                            assets[it["picture_url"]] = storage.read_bytes(_key(it["picture_url"]))
                        except Exception:
                            pass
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
                    png, ink = await asyncio.to_thread(render_slide, lesson, key[0], key[1], None, assets)
                    storage_key = f"videos/{video.id}/slides/{s.order:03d}_{uuid.uuid4().hex[:8]}.png"
                    hit = (storage.put_bytes(storage_key, png, "image/png"), ink)
                    cache[key] = hit
                url, ink = hit
                # Ink boxes drive the handwriting animation at render (whiteboard).
                # The teacher variant rides along so render knows to animate it.
                # Visual aid that plays while this scene's item is spoken.
                panel = {}
                items = lesson["slides"][key[0]]["items"]
                if 0 < key[1] <= len(items) and item_visual(items[key[1] - 1]):
                    kind, ref = item_visual(items[key[1] - 1])
                    if kind == "anim" or ref in assets:
                        px, py, pw, ph = panel_box(lesson)
                        panel = {"panel": {"kind": kind, "ref": ref, "x": px, "y": py, "w": pw, "h": ph,
                                           "theme": lesson["theme"]}}
                # A student's line: the student talks in the middle, the teacher listens.
                student = scene_student(lesson, {"slide": key[0], "reveal": key[1]})
                if student:
                    panel = {}
                s.slide = json.dumps({"slide": key[0], "reveal": key[1],
                                      **({"write": ink, "bg": bg} if ink else {}),
                                      **({"teacher": lesson["teacher"]} if lesson["teacher"] else {}),
                                      **({"student": student} if student else {}),
                                      **panel})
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
