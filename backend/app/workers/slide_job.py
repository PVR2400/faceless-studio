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

    from app.config import settings as _settings

    if bible.get("talking"):
        # Never fall back to pictures silently: the user asked for video.
        if not _settings.REPLICATE_API_TOKEN:
            raise ValueError("🗣 Real talking video is ON, but the WORKER has no REPLICATE_API_TOKEN — add it to the "
                             "worker service (balanced-sparkle) variables too, or untick Real talking video")
        if _settings.STORAGE_BACKEND.lower() != "r2":
            raise ValueError("🗣 Real talking video needs R2 storage (Replicate must download the pictures and audio)")
        await _log(session, job, "Visuals: 🗣 real talking video (Replicate)")
        return await _story_talking(session, job, video, lesson, targets, storage, bible, language)
    await _log(session, job, "Visuals: picture drama cards (🗣 Real talking video is OFF for this series)")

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


TALK_PARALLEL = 4  # Replicate runs at once


def _img_ext(data: bytes) -> tuple[str, str]:
    if data[:4] == b"\x89PNG":
        return ".png", "image/png"
    if data[:4] == b"RIFF":
        return ".webp", "image/webp"
    return ".jpg", "image/jpeg"


async def _story_talking(session, job, video, lesson: dict, targets, storage, bible: dict, language: str) -> int | None:
    """Web series "real talking video": per scene, a picture of each speaking
    character IN the place (face kept from their portrait), then every line =
    a lip-synced clip of that picture speaking the line's audio, with the name
    and subtitle on top. Title card and narrator lines stay stills; a line whose
    clip fails falls back to its still picture."""
    from app.services import replicate_client as rc
    from app.services.series import NARRATOR, find_char, shot_prompt, story_overlay_png, talk_prompt

    def line_of(s):
        spec = json.loads(s.slide)
        si, rv = int(spec.get("slide", 0)), int(spec.get("reveal", 0))
        if si >= len(lesson["slides"]):
            return si, rv, None, {}
        sl = lesson["slides"][si]
        items = sl.get("items") or []
        it = items[rv - 1] if sl.get("type") != "title" and 0 < rv <= len(items) else {}
        cid = it.get("char") if it.get("char") not in (None, NARRATOR) else None
        return si, rv, cid, it

    targets = [s for s in targets if int(json.loads(s.slide).get("slide", 0)) < len(lesson["slides"])]
    sem = asyncio.Semaphore(TALK_PARALLEL)

    async def limited(coro):
        async with sem:
            return await coro

    first_error: str | None = None  # reported if nothing at all could be made

    # 1 · Character shots (one per scene per speaking character; reused by every line).
    need = []
    for s in targets:
        si, rv, cid, _ = line_of(s)
        if cid and not (lesson["slides"][si].get("shots") or {}).get(cid) and (si, cid) not in need:
            need.append((si, cid))

    async def make_shot(si, cid):
        c = find_char(bible, cid)
        portrait = ((c or {}).get("portraits") or {}).get("calm") or next(iter(((c or {}).get("portraits") or {}).values()), None)
        if not (c and portrait):
            raise ValueError(f"{cid} has no portrait yet")
        data = await rc.character_shot(storage.presign_get(_key(portrait)),
                                       shot_prompt(bible, c, lesson["slides"][si], language), seed=c.get("seed"))
        return si, cid, data

    if need:
        await _log(session, job, f"Talking video: drawing {len(need)} character shot(s) in their scenes "
                                 f"(Replicate {rc.settings.REPLICATE_SHOT_MODEL})…")
        tasks = [asyncio.create_task(limited(make_shot(si, cid))) for si, cid in need]
        done_n = 0
        for fut in asyncio.as_completed(tasks):
            try:
                si, cid, data = await fut
                ext, ctype = _img_ext(data)
                url = storage.put_bytes(f"videos/{video.id}/shots/{si:02d}_{cid}_{uuid.uuid4().hex[:6]}{ext}", data, ctype)
                lesson["slides"][si].setdefault("shots", {})[cid] = url
            except rc.ReplicateError:
                for t in tasks:
                    t.cancel()
                raise
            except Exception as e:
                first_error = first_error or f"character shot: {str(e)[:300]}"
                await _log(session, job, f"Shot skipped ({str(e)[:200]})")
            done_n += 1
            job.progress = int(done_n / len(need) * 30)
            video.lesson = json.dumps(lesson, ensure_ascii=False)
            await session.commit()

    # 2 · Talking clips (lines with a speaker + shot + audio); stills for the rest.
    portraits: dict[str, bytes] = {}

    async def still(s, si, rv, cid, picture: str | None):
        """Picture with a slow zoom + overlay (title card, narrator, fallbacks)."""
        sl = lesson["slides"][si]
        if picture:
            png = await asyncio.to_thread(story_overlay_png, bible, lesson, si, rv, {}, language, True)
            vis = picture
        else:  # no shot of the speaker: classic drama card over the place
            for k in ([f"{cid}:calm"] if cid else []):
                c = find_char(bible, cid)
                u = ((c or {}).get("portraits") or {}).get("calm")
                if u and k not in portraits:
                    try:
                        portraits[k] = storage.read_bytes(_key(u))
                    except Exception:
                        pass
            png = await asyncio.to_thread(story_overlay_png, bible, lesson, si, rv, portraits, language,
                                          sl.get("type") != "title" and not cid)
            vis = sl.get("bg_url")
        if not vis:  # no picture at all: the overlay on a dark gradient as a still
            import io as _io

            from PIL import Image

            from app.services.picture_scenes import picture_base

            base = picture_base(None)
            base.alpha_composite(Image.open(_io.BytesIO(png)).convert("RGBA"))
            buf = _io.BytesIO()
            base.convert("RGB").save(buf, "PNG")
            s.visual_url = storage.put_bytes(f"videos/{video.id}/slides/{s.order:03d}_{uuid.uuid4().hex[:6]}.png",
                                             buf.getvalue(), "image/png")
            s.slide = json.dumps({"slide": si, "reveal": rv})
        else:
            ov = storage.put_bytes(f"videos/{video.id}/slides/{s.order:03d}_{uuid.uuid4().hex[:6]}_ov.png", png,
                                   "image/png")
            s.visual_url = vis
            s.slide = json.dumps({"slide": si, "reveal": rv, "overlay": ov, "kb": 1})
        s.motion, s.visual_type, s.sub_visuals = "static", "image", None

    clip_jobs = []
    stills = 0
    for s in targets:
        si, rv, cid, it = line_of(s)
        shot = (lesson["slides"][si].get("shots") or {}).get(cid) if cid else None
        if cid and shot and s.audio_url:
            clip_jobs.append((s, si, rv, cid, it, shot))
        else:
            await still(s, si, rv, cid, shot)
            stills += 1
    await session.commit()

    secs = sum(float(s.audio_duration or 0) for s, *_ in clip_jobs)
    await _log(session, job, f"Talking video: {len(clip_jobs)} lip-synced clip(s), ~{secs:.0f} s "
                             f"(≈ ${secs * 0.025:.2f} at 720p, {rc.settings.REPLICATE_AVATAR_MODEL}); {stills} still(s)")

    async def make_clip(cj):
        s, si, rv, cid, it, shot = cj
        try:
            data = await rc.talking_clip(storage.presign_get(_key(shot)), storage.presign_get(_key(s.audio_url)),
                                         talk_prompt(find_char(bible, cid), it.get("emotion")))
            return cj, data
        except Exception as e:  # returned, so every result maps back to its line
            return cj, e

    tasks = [asyncio.create_task(limited(make_clip(cj))) for cj in clip_jobs]
    ok_ids: set[int] = set()
    finished = 0
    billing_error = None
    for fut in asyncio.as_completed(tasks):
        try:
            (s, si, rv, cid, it, shot), res = await fut
        except asyncio.CancelledError:
            continue
        await session.refresh(job)
        if job.status == "cancelled":
            for t in tasks:
                t.cancel()
            await _log(session, job, "Stopped by user — keeping finished scenes")
            job.finished_at = datetime.now(timezone.utc)
            await session.commit()
            return None
        if isinstance(res, Exception):
            first_error = first_error or f"talking clip: {str(res)[:300]}"
            if isinstance(res, rc.ReplicateError) and billing_error is None:
                billing_error = res
                for t in tasks:
                    t.cancel()
            await _log(session, job, f"Scene {s.order}: clip failed — using the still picture ({str(res)[:200]})")
        else:
            clip = storage.put_bytes(f"videos/{video.id}/talk/{s.order:03d}_{uuid.uuid4().hex[:6]}.mp4", res,
                                     "video/mp4")
            png = await asyncio.to_thread(story_overlay_png, bible, lesson, si, rv, {}, language, True)
            ov = storage.put_bytes(f"videos/{video.id}/slides/{s.order:03d}_{uuid.uuid4().hex[:6]}_ov.png", png,
                                   "image/png")
            s.visual_url = clip
            s.slide = json.dumps({"slide": si, "reveal": rv, "overlay": ov})
            s.motion, s.visual_type, s.sub_visuals = "static", "video", None
            ok_ids.add(s.id)
        finished += 1
        job.progress = 30 + int(finished / max(1, len(clip_jobs)) * 70)
        await session.commit()
    # Lines without a clip (failed, or skipped after a billing error) -> the still shot.
    for s, si, rv, cid, it, shot in clip_jobs:
        if s.id not in ok_ids:
            await still(s, si, rv, cid, shot)
    await session.commit()
    speaking = sum(1 for s in targets if line_of(s)[2])
    await _log(session, job, f"Talking video: {len(ok_ids)} of {speaking} spoken line(s) became clips"
                             + (f" — first problem: {first_error}" if first_error and len(ok_ids) < speaking else ""))
    if billing_error is not None:
        raise billing_error
    if speaking and not ok_ids:  # asked for video, got only pictures: fail with the reason
        why = first_error or ("no character shots" if not clip_jobs else "unknown")
        raise RuntimeError(f"Talking video: 0 of {speaking} spoken lines became clips — {why}")
    return len(targets)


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
