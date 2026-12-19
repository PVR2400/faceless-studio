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
MAX_PICTURES_FULLSCREEN = 28  # full-screen picture style: the picture IS the scene


def _key(url: str) -> str:
    return url.split("/files/", 1)[-1] if "/files/" in url else url.lstrip("/")


async def _make_pictures(session, job, video, lesson: dict, storage) -> bool:
    """Generate the free cartoon pictures the lesson asks for (once each)."""
    from app.services.image_gen import generate_image_any
    from app.services.lesson_anim import PICTURE_STYLE
    from app.services.picture_scenes import PICTURE_STYLE_CINEMATIC

    todo = [(si, ii, it) for si, s in enumerate(lesson["slides"]) for ii, it in enumerate(s["items"])
            if it.get("picture") and not it.get("picture_url")]
    have = sum(1 for s in lesson["slides"] for it in s["items"] if it.get("picture_url"))
    changed = False
    full = lesson.get("theme") == "pictures"
    cap = MAX_PICTURES_FULLSCREEN if full else MAX_PICTURES_FACTS if lesson.get("format") == "facts" else MAX_PICTURES
    style = PICTURE_STYLE_CINEMATIC if full else PICTURE_STYLE
    for si, ii, it in todo[: max(0, cap - have)]:
        try:
            data, provider = await generate_image_any(style + it["picture"])
            key = f"videos/{video.id}/pics/s{si:02d}_i{ii:02d}_{uuid.uuid4().hex[:6]}.png"
            it["picture_url"] = storage.put_bytes(key, data, "image/png")
            changed = True
            await _log(session, job, f"Picture for slide {si + 1}: {it['picture'][:60]!r} ({provider})")
        except Exception as e:
            await _log(session, job, f"Picture skipped for slide {si + 1} ({str(e)[:160]})")
    return changed
from app.storage import get_storage


async def _picture_scenes(session, job, video, lesson: dict, targets, assets: dict, storage) -> int | None:
    """Full-screen picture style: each scene = the item's picture (moving) +
    a caption overlay; built-in animations play big over a blurred picture.
    Returns the number of scenes done, None when stopped by the user."""
    from app.models import Channel
    from app.services.picture_scenes import ANIM_BOX, overlay_png, scene_picture, still_scene_png

    channel = await session.get(Channel, video.channel_id)
    name = (channel.name if channel else "") or ""
    overlays: dict[tuple[int, int], str] = {}
    done = 0
    for s in targets:
        await session.refresh(job)
        if job.status == "cancelled":
            await _log(session, job, "Stopped by user — keeping finished scenes")
            job.finished_at = datetime.now(timezone.utc)
            await session.commit()
            return None
        spec = json.loads(s.slide)
        si, rv = int(spec.get("slide", 0)), int(spec.get("reveal", 0))
        if si >= len(lesson["slides"]):
            continue
        items = lesson["slides"][si]["items"]
        vis = item_visual(items[rv - 1]) if 0 < rv <= len(items) else None
        pic = scene_picture(lesson, si, rv)
        pic_bytes = assets.get(pic) if pic else None
        tag = uuid.uuid4().hex[:8]
        if vis and vis[0] == "anim":
            png = await asyncio.to_thread(still_scene_png, lesson, si, rv, pic_bytes, name, True)
            s.visual_url = storage.put_bytes(f"videos/{video.id}/slides/{s.order:03d}_{tag}.png", png, "image/png")
            x, y, w, h = ANIM_BOX
            s.slide = json.dumps({"slide": si, "reveal": rv,
                                  "panel": {"kind": "anim", "ref": vis[1], "x": x, "y": y, "w": w, "h": h,
                                            "theme": "colour"}})
            s.motion = "static"
        elif pic_bytes:
            ov = overlays.get((si, rv))
            if ov is None:
                png = await asyncio.to_thread(overlay_png, lesson, si, rv, name)
                ov = storage.put_bytes(f"videos/{video.id}/slides/{s.order:03d}_{tag}_ov.png", png, "image/png")
                overlays[(si, rv)] = ov
            s.visual_url = pic
            s.slide = json.dumps({"slide": si, "reveal": rv, "overlay": ov, "kb": 1})
            s.motion = "static"
        else:
            png = await asyncio.to_thread(still_scene_png, lesson, si, rv, None, name, False)
            s.visual_url = storage.put_bytes(f"videos/{video.id}/slides/{s.order:03d}_{tag}.png", png, "image/png")
            s.slide = json.dumps({"slide": si, "reveal": rv})
            s.motion = "static"
        s.visual_type = "image"
        s.sub_visuals = None
        done += 1
        job.progress = int(done / max(1, len(targets)) * 100)
        await session.commit()
    return done


async def _story_scenes(session, job, video, lesson: dict, targets, storage) -> int | None:
    """Web series "drama cards": every line = the place's background (slow zoom)
    + the speaker's mood portrait, the other character dimmed, and the subtitle.
    New places get one AI background, saved in the series so later episodes reuse it."""
    from app.models import Series
    from app.services.image_gen import generate_image_any
    from app.services.series import background_prompt, dump_bible, load_bible, mood_of, scene_pair, story_overlay_png

    series = await session.get(Series, video.series_id or lesson.get("series_id") or 0)
    if series is None:
        raise ValueError("This episode's series no longer exists")
    bible = load_bible(series.bible)
    genres = bible.get("genres") or []
    language = series.language

    # 1 · Backgrounds (one per place; the episode card uses the series poster).
    changed = False
    for si, sl in enumerate(lesson["slides"]):
        if sl.get("type") == "title":
            if bible.get("poster_url") and not sl.get("bg_url"):
                sl["bg_url"] = bible["poster_url"]
                changed = True
            continue
        if sl.get("bg_url"):
            continue
        known = (bible.get("places") or {}).get(sl.get("title") or "")
        if known:
            sl["bg_url"] = known
            changed = True
            continue
        await session.refresh(job)
        if job.status == "cancelled":
            return None
        try:
            data, provider = await generate_image_any(background_prompt(sl.get("bg") or sl.get("title") or "", genres))
            url = storage.put_bytes(f"series/{series.id}/places/{uuid.uuid4().hex[:10]}.png", data, "image/png")
            sl["bg_url"] = url
            changed = True
            await session.refresh(series)
            cur = load_bible(series.bible)
            cur.setdefault("places", {})[sl.get("title") or f"place {si}"] = url
            series.bible = dump_bible(cur)
            bible = cur
            await _log(session, job, f"Background: {sl.get('title')!r} ({provider})")
        except Exception as e:
            await _log(session, job, f"Background skipped for {sl.get('title')!r} ({str(e)[:160]})")
        job.progress = min(40, job.progress + 2 if job.progress else 2)
        await session.commit()
    if changed:
        video.lesson = json.dumps(lesson, ensure_ascii=False)
        await session.commit()

    # 2 · Portraits needed by these lines.
    portraits: dict[str, bytes] = {}

    def portrait(cid: str, mood: str) -> None:
        k = f"{cid}:{mood}"
        if k in portraits:
            return
        c = next((c for c in bible.get("characters") or [] if c["id"] == cid), None)
        url = ((c or {}).get("portraits") or {}).get(mood)
        if url:
            try:
                portraits[k] = storage.read_bytes(_key(url))
            except Exception:
                pass

    # 3 · Overlays per line.
    done = 0
    for s in targets:
        await session.refresh(job)
        if job.status == "cancelled":
            await _log(session, job, "Stopped by user — keeping finished scenes")
            job.finished_at = datetime.now(timezone.utc)
            await session.commit()
            return None
        spec = json.loads(s.slide)
        si, rv = int(spec.get("slide", 0)), int(spec.get("reveal", 0))
        if si >= len(lesson["slides"]):
            continue
        sl = lesson["slides"][si]
        me, other = scene_pair(lesson, si, rv) if sl.get("type") != "title" else (None, None)
        items = sl.get("items") or []
        if me:
            portrait(me, mood_of(items[rv - 1].get("emotion")))
            portrait(me, "calm")
        if other:
            portrait(other, "calm")
        png = await asyncio.to_thread(story_overlay_png, bible, lesson, si, rv, portraits, language)
        ov = storage.put_bytes(f"videos/{video.id}/slides/{s.order:03d}_{uuid.uuid4().hex[:6]}_ov.png", png, "image/png")
        if sl.get("bg_url"):
            s.visual_url = sl["bg_url"]
            s.slide = json.dumps({"slide": si, "reveal": rv, "overlay": ov, "kb": 1})
        else:  # no background picture: the overlay on a dark gradient as a still
            from app.services.picture_scenes import picture_base
            from PIL import Image
            import io as _io

            base = picture_base(None)
            base.alpha_composite(Image.open(_io.BytesIO(png)).convert("RGBA"))
            buf = _io.BytesIO()
            base.convert("RGB").save(buf, "PNG")
            s.visual_url = storage.put_bytes(f"videos/{video.id}/slides/{s.order:03d}_{uuid.uuid4().hex[:6]}.png",
                                             buf.getvalue(), "image/png")
            s.slide = json.dumps({"slide": si, "reveal": rv})
        s.motion = "static"
        s.visual_type = "image"
        s.sub_visuals = None
        done += 1
        job.progress = 40 + int(done / max(1, len(targets)) * 60)
        await session.commit()
    return done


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
            if lesson.get("format") == "story":
                done = await _story_scenes(session, job, video, lesson, targets, storage)
                if done is None:
                    return
                if all(s.visual_url for s in scenes) and video.status not in ("rendered", "rendering"):
                    video.status = "visuals_ready"
                job.status = "done"
                job.finished_at = datetime.now(timezone.utc)
                await _log(session, job, f"Done — {done} drama card scene(s)")
                await session.commit()
                if scene_id is None and all(s.visual_url for s in scenes):
                    from app.workers.autochain import chain_next

                    await chain_next(video, "slides", lambda m: _log(session, job, m))
                return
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
            if lesson.get("theme") == "pictures":
                done = await _picture_scenes(session, job, video, lesson, targets, assets, storage)
                if done is None:
                    return
                if all(s.visual_url for s in scenes) and video.status not in ("rendered", "rendering"):
                    video.status = "visuals_ready"
                job.status = "done"
                job.finished_at = datetime.now(timezone.utc)
                await _log(session, job, f"Done — {done} full-screen picture scene(s)")
                await session.commit()
                return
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
