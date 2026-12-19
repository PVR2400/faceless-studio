"""Videos router."""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..db import get_db
from ..models import Channel, Job, Publication, Scene, Video
from ..schemas import JobOut, ManualVideoCreate, SceneOut, VideoCreate, VideoOut
from ..queue import enqueue_job
from ..services.claude_client import generate_seo_metadata
from ..services.music_gen import generate_track
from ..services.thumbnail import compose_thumbnail, generate_base_image
from ..services.lesson_slides import video_language
from ..services.overlay import normalize_playlist_raw
from ..services.script_import import insert_channel_cta, parse_script_import
from ..services.visual_prompt import build_visual_prompt
from ..services.stock import fetch_music_bytes, fetch_music_bytes_by_url
from ..storage import get_storage

log = logging.getLogger(__name__)

AUDIO_EXT = {".mp3", ".wav", ".ogg", ".m4a", ".flac"}

router = APIRouter(prefix="/videos", tags=["videos"])


def _lesson_create_extras(payload: VideoCreate) -> dict:
    """Syllabus + optional teacher voice for a new lesson."""
    from ..services.lesson_slides import SYLLABI, clean_voice

    lang = payload.language if payload.language in ("en-IN", "te-IN") else "en-IN"
    extra = {"syllabus": payload.syllabus if payload.syllabus in SYLLABI else ("cbse" if lang == "en-IN" else "ap_ts")}
    voice = clean_voice({"model": payload.voice_model, "id": payload.voice_id, "pace": payload.voice_pace})
    if voice:
        extra["voice"] = voice
    if payload.target_minutes:
        extra["target_minutes"] = max(1.0, min(30.0, float(payload.target_minutes)))
    if payload.lesson_format == "facts":
        # Facts video: the host narrates a countdown of N facts as stories over
        # pictures; the creator's recorded clips are placed around it.
        extra["format"] = "facts"
        extra["facts_count"] = max(5, min(15, int(payload.facts_count or 7)))
        extra["fact_seconds"] = max(45, min(240, int(payload.fact_seconds or 105)))
        if payload.recent:
            extra["recent"] = True
        extra["quiz"] = payload.quiz is not False
    return extra


@router.post("", response_model=VideoOut, status_code=201)
async def create_video(payload: VideoCreate, db: AsyncSession = Depends(get_db)):
    is_lesson = (payload.kind or "") == "lesson"
    target_words = payload.target_words
    if is_lesson and payload.target_minutes:
        from ..services.lesson_slides import lesson_target_words

        # Length = voice length: minutes x speaking rate (language) x voice speed.
        target_words = lesson_target_words(
            max(1.0, min(30.0, float(payload.target_minutes))),
            payload.language or "en-IN",
            payload.voice_pace or 1.0,
        )
    extras = _lesson_create_extras(payload) if is_lesson else {}
    if extras.get("format") == "facts":
        # Series + Part number: the topic is the series; Part = next in this language.
        from ..services.facts_library import channel_facts, next_part, series_key

        lang = "en" if (payload.language or "").startswith("en") else "te"
        extras["series"] = series_key(payload.topic)
        extras["part"] = next_part(await channel_facts(db, payload.channel_id), payload.topic, lang)
    v = Video(
        channel_id=payload.channel_id,
        topic=payload.topic,
        target_words=target_words,
        kind="lesson" if is_lesson else None,
        lesson=json.dumps(
            {
                **extras,
                "language": payload.language if payload.language in ("en-IN", "te-IN") else "en-IN",
                "class_name": (payload.class_name or "").strip(),
                "subject": (payload.subject or "").strip(),
                "theme": (payload.theme if payload.theme in ("whiteboard", "board", "colour")
                          or (payload.theme == "pictures" and extras.get("format") == "facts") else "whiteboard"),
                "teacher": payload.teacher if payload.teacher in ("female", "male", "none") else "female",
                "slides": [],
            },
            ensure_ascii=False,
        ) if is_lesson else None,
    )
    db.add(v)
    await db.commit()
    await db.refresh(v)
    # Queue script job
    await enqueue_job(v.id, "script")
    return v


@router.post("/manual", response_model=VideoOut, status_code=201)
async def create_video_manual(payload: ManualVideoCreate, db: AsyncSession = Depends(get_db)):
    """Create a video from a user-pasted script — scenes split locally, no API call."""
    channel = await db.get(Channel, payload.channel_id)
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    title = (payload.title or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="Title is required for a manual video")
    script = (payload.script or "").strip()
    word_count = len(script.split())
    if word_count < 20:
        raise HTTPException(
            status_code=400,
            detail="Script too short — paste at least about 20 words of narration",
        )
    scenes_data = parse_script_import(script, payload.words_per_scene)
    if not scenes_data:
        raise HTTPException(status_code=400, detail="Could not find any scenes in that script")
    # Channel-standard intro/subscribe notes are added by default (same as
    # Automated script generation) so manual videos never miss them.
    scenes_data = insert_channel_cta(
        scenes_data, channel.intro_text, channel.subscribe_mid_text, channel.subscribe_end_text
    )
    v = Video(
        channel_id=payload.channel_id,
        topic=(payload.topic or "").strip() or title,
        title=title,
        description=(payload.description or "").strip() or None,
        tags=[t.strip() for t in (payload.tags or []) if t and t.strip()] or None,
        script="\n\n".join(s["narration"] for s in scenes_data),
        target_words=word_count,
        status="scripted",
    )
    db.add(v)
    await db.flush()
    motions = ["zoom_in", "zoom_out", "pan_left", "pan_right"]
    for i, s in enumerate(scenes_data):
        db.add(
            Scene(
                video_id=v.id,
                order=i + 1,
                narration=s["narration"],
                visual_prompt=s["visual_prompt"],
                image_keywords=s.get("image_keywords"),
                motion=s.get("motion") or motions[i % len(motions)],
            )
        )
    await db.commit()
    await db.refresh(v)
    return v


async def _youtube_url_map(db: AsyncSession, video_ids: list[int]) -> dict[int, str]:
    if not video_ids:
        return {}
    from ..models import Publication

    rows = (
        await db.execute(
            select(Publication)
            .where(
                Publication.video_id.in_(video_ids),
                Publication.platform == "youtube",
                Publication.asset_kind == "video",  # not the fact Shorts
                Publication.status == "done",
                Publication.url.is_not(None),
            )
            .order_by(Publication.created_at.desc())
        )
    ).scalars().all()
    out: dict[int, str] = {}
    for p in rows:
        out.setdefault(p.video_id, p.url)  # newest first wins
    return out


@router.get("", response_model=list[VideoOut])
async def list_videos(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Video).order_by(Video.created_at.desc()))
    videos = list(result.scalars().all())
    urls = await _youtube_url_map(db, [v.id for v in videos])
    out = []
    for v in videos:
        vo = VideoOut.model_validate(v)
        vo.youtube_url = urls.get(v.id)
        out.append(vo)
    return out


def _lesson_visuals(lesson: dict) -> dict:
    """{"slide:reveal": {"kind": "anim"|"picture", "label": str, "ready": bool}} for items with a
    visual aid — the scene that speaks that item plays it."""
    from ..services.lesson_anim import parse_anim

    out: dict[str, dict] = {}
    for si, sl in enumerate(lesson.get("slides") or []):
        for ii, it in enumerate((sl or {}).get("items") or []):
            if not isinstance(it, dict):
                continue
            if it.get("anim") and parse_anim(it["anim"]):
                name, args = parse_anim(it["anim"])
                label = name.replace("_", " ") + (": " + " · ".join(a for a in args if a) if any(args) else "")
                out[f"{si}:{ii + 1}"] = {"kind": "anim", "label": label[:90], "ready": True}
            elif it.get("picture"):
                out[f"{si}:{ii + 1}"] = {"kind": "picture", "label": str(it["picture"])[:90],
                                         "ready": bool(it.get("picture_url")), "url": it.get("picture_url") or None}
    return out


async def _series_el_voices(db: AsyncSession, v: Video) -> dict | None:
    """For an episode of a series voiced by ElevenLabs: the model string and the
    series' cast of account voices, so the editor can pick them per scene."""
    if not getattr(v, "series_id", None):
        return None
    from ..config import settings
    from ..models import Series
    from ..services.elevenlabs_tts import PROVIDER_PREFIX
    from ..services.series import load_bible

    s = await db.get(Series, v.series_id)
    if not s:
        return None
    b = load_bible(s.bible)
    if b.get("voice_provider") != "elevenlabs" or not b.get("el_voices"):
        return None
    return {
        "model": PROVIDER_PREFIX + (settings.ELEVENLABS_MODEL or "eleven_v3"),
        "voices": [{"id": x["id"], "name": x.get("name") or x["id"], "gender": x.get("gender") or ""}
                   for x in b["el_voices"] if x.get("id")],
    }


@router.get("/{video_id}", response_model=dict)
async def get_video(video_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Video).where(Video.id == video_id).options(selectinload(Video.scenes))
    )
    v = result.scalar_one_or_none()
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    jobs_result = await db.execute(
        select(Job).where(Job.video_id == v.id).order_by(Job.created_at.desc()).limit(15)
    )
    jobs = list(jobs_result.scalars().all())
    video_out = VideoOut.model_validate(v)
    video_out.youtube_url = (await _youtube_url_map(db, [v.id])).get(v.id)
    lesson_theme = lesson_teacher = lesson_check = lesson_language = lesson_notes = lesson_qbank = None
    lesson_voice = lesson_syllabus = lesson_thumb = lesson_pause = None
    lesson_visuals = None
    lesson_chapters_out = None
    if v.kind == "lesson":
        try:
            _ld = json.loads(v.lesson or "{}") or {}
        except Exception:
            _ld = {}
        lesson_theme = _ld.get("theme") or "whiteboard"
        lesson_teacher = _ld.get("teacher") if _ld.get("teacher") in ("female", "male") else "none"
        lesson_check = _lesson_check_payload(_ld)
        lesson_language = _ld.get("language") or None
        from ..storage import public_files_ready

        lesson_notes = {"public_ready": public_files_ready(), "url": _ld.get("notes_url") or None}
        from ..services.question_bank import qbank_payload

        lesson_qbank = qbank_payload(_ld)
        from ..services.lesson_slides import DEFAULT_SYLLABUS, clean_voice

        lesson_voice = clean_voice(_ld.get("voice"))
        from ..services.lesson_thumb import thumb_text

        lesson_thumb = thumb_text(_ld, v.topic or "", v.title or "")
        lesson_pause = _ld.get("pause") or "normal"
        from ..services.lesson_slides import _fmt_ts, lesson_chapters, normalize_lesson as _nlc, scene_timing

        if v.scenes and all(sc.audio_duration for sc in v.scenes):
            try:
                _cl = _nlc(_ld)
                lesson_chapters_out = [
                    {"t": _fmt_ts(st), "title": ti}
                    for st, ti in lesson_chapters(_cl, scene_timing(
                        _cl, v.scenes,
                        (_cl.get("rendered_pause") or "off") if v.final_url else (_cl.get("pause") or "normal"),
                    ))
                ]
            except Exception:
                lesson_chapters_out = []
        lesson_syllabus = _ld.get("syllabus") or DEFAULT_SYLLABUS
        lesson_visuals = _lesson_visuals(_ld)
    return {
        "el_voices": await _series_el_voices(db, v),
        "lesson_visuals": lesson_visuals,
        "lesson_voice": lesson_voice,
        "lesson_thumb": lesson_thumb,
        "lesson_pause": lesson_pause,
        "lesson_chapters": lesson_chapters_out,
        "lesson_syllabus": lesson_syllabus,
        "video": video_out,
        "lesson_theme": lesson_theme,
        "lesson_teacher": lesson_teacher,
        "lesson_check": lesson_check if v.kind == "lesson" else None,
        "lesson_language": lesson_language,
        "lesson_format": (_ld.get("format") or "chapter") if v.kind == "lesson" else None,
        "lesson_notes": lesson_notes,
        "lesson_qbank": lesson_qbank,
        "scenes": [SceneOut.model_validate(s) for s in v.scenes],
        "jobs": [JobOut.model_validate(j) for j in jobs],
    }


def _lesson_check_payload(lesson_data: dict) -> dict:
    """Maths-check summary + flagged items for the editor's review panel."""
    from ..services.math_check import issues, summarize

    math_items = sum(
        1 for s in lesson_data.get("slides") or [] for it in s.get("items") or []
        if isinstance(it, dict) and it.get("kind") == "math" and it.get("show")
    )
    summary = summarize(lesson_data)
    return {
        "summary": summary,
        "math_items": math_items,
        "checked": bool(math_items) and sum(summary.values()) >= math_items,
        "issues": issues(lesson_data),
    }


async def _load_lesson(db: AsyncSession, video_id: int) -> tuple[Video, dict]:
    from ..services.lesson_slides import normalize_lesson

    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    if v.kind != "lesson" or not v.lesson:
        raise HTTPException(status_code=400, detail="Not a lesson video")
    return v, normalize_lesson(v.lesson)


@router.post("/{video_id}/lesson/check")
async def check_lesson_math(video_id: int, db: AsyncSession = Depends(get_db)):
    """Run the SymPy maths check on the lesson (free, a second or two)."""
    from ..services.math_check import check_lesson

    v, lesson = await _load_lesson(db, video_id)
    await asyncio.to_thread(check_lesson, lesson)
    v.lesson = json.dumps(lesson, ensure_ascii=False)
    await db.commit()
    return _lesson_check_payload(lesson)


@router.get("/{video_id}/lesson/notes.pdf")
async def lesson_notes_pdf(video_id: int, db: AsyncSession = Depends(get_db)):
    """Printable A4 study notes built from the lesson (free, always current)."""
    from ..services.lesson_notes import build_notes_pdf, notes_filename
    from ..services.math_check import summarize

    v, lesson = await _load_lesson(db, video_id)
    if not lesson["slides"]:
        raise HTTPException(status_code=400, detail="The lesson has no slides yet")
    channel = await db.get(Channel, v.channel_id)
    url = (await _youtube_url_map(db, [v.id])).get(v.id)
    summary = summarize(lesson)
    try:
        pdf = await asyncio.to_thread(
            build_notes_pdf, lesson, channel.name if channel else "", url,
            summary["ok"] > 0 and summary["error"] == 0,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{notes_filename(lesson)}"'},
    )


@router.post("/{video_id}/lesson/notes/link")
async def lesson_notes_link(video_id: int, db: AsyncSession = Depends(get_db)):
    """Publish the notes PDF to public hosting; returns a stable link for
    YouTube descriptions / WhatsApp / Telegram (re-running refreshes the PDF)."""
    from ..services.lesson_notes import notes_supported, upload_public_notes
    from ..storage import public_files_ready

    v, lesson = await _load_lesson(db, video_id)
    if not public_files_ready():
        raise HTTPException(status_code=400, detail="Public notes hosting is not set up yet "
                                                    "(R2_PUBLIC_BUCKET_NAME + PUBLIC_FILES_BASE_URL)")
    if not lesson["slides"] or not notes_supported(lesson):
        raise HTTPException(status_code=400, detail="PDF notes are available for English lessons with slides")
    channel = await db.get(Channel, v.channel_id)
    yt = (await _youtube_url_map(db, [v.id])).get(v.id)
    try:
        url = await asyncio.to_thread(upload_public_notes, v.id, lesson, channel.name if channel else "", yt)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Notes upload failed: {str(e)[:200]}")
    v.lesson = json.dumps(lesson, ensure_ascii=False)
    await db.commit()
    return {"url": url}


@router.post("/{video_id}/lesson/qbank", status_code=202)
async def generate_lesson_qbank(video_id: int, db: AsyncSession = Depends(get_db)):
    """Queue Claude to write the paid question bank (replaces an existing one)."""
    from ..services.lesson_notes import notes_supported

    v, lesson = await _load_lesson(db, video_id)
    if not lesson["slides"] or not notes_supported(lesson):
        raise HTTPException(status_code=400, detail="Question banks are available for English lessons with slides")
    return {"job_id": await enqueue_job(v.id, "qbank")}


@router.get("/{video_id}/fact-shorts")
async def list_fact_shorts(video_id: int, db: AsyncSession = Depends(get_db)):
    """The fact Shorts of a facts video + their YouTube upload state."""
    from ..models import Publication
    from ..services.fact_shorts import fact_slides, shorts_payload

    v, lesson = await _load_lesson(db, video_id)
    items = shorts_payload(lesson)
    ids = [s["pub_id"] for s in items if s.get("pub_id")]
    pubs = {}
    if ids:
        rows = (await db.execute(select(Publication).where(Publication.id.in_(ids)))).scalars().all()
        pubs = {p.id: p for p in rows}
    for s in items:
        p = pubs.get(s.get("pub_id"))
        s["pub_status"] = p.status if p else None
        s["pub_error"] = p.error if p else None
        if p and p.url:
            s["yt_url"] = p.url
    return {
        "facts": [n for n, _, _ in fact_slides(lesson)],
        "shorts": items,
        "full_video_url": (await _youtube_url_map(db, [v.id])).get(v.id),
    }


@router.post("/{video_id}/fact-shorts", status_code=202)
async def make_fact_shorts(video_id: int, payload: dict | None = None, db: AsyncSession = Depends(get_db)):
    """Queue: write (Claude) + voice + render 45-60 s vertical Shorts, one per fact.
    payload: {facts: [numbers] (default all), rewrite: bool (new scripts)}"""
    from ..models import Job
    from ..services.fact_shorts import fact_slides

    v, lesson = await _load_lesson(db, video_id)
    if lesson.get("format") != "facts" or not fact_slides(lesson):
        raise HTTPException(status_code=400, detail="Fact Shorts are for Facts videos with written facts")
    running = (await db.execute(select(Job).where(
        Job.video_id == v.id, Job.type == "fshorts", Job.status.in_(["queued", "running"])))).scalars().first()
    if running:
        raise HTTPException(status_code=409, detail="Shorts are already being made for this video")
    opts = payload or {}
    facts = opts.get("facts")
    if facts is not None and (not isinstance(facts, list) or not all(isinstance(n, int) for n in facts)):
        raise HTTPException(status_code=400, detail="facts must be a list of fact numbers")
    arg = json.dumps({"facts": facts, "rewrite": opts.get("rewrite") is True})
    return {"job_id": await enqueue_job(v.id, "fshorts", arg=arg)}


@router.patch("/{video_id}/fact-shorts/{fact}")
async def edit_fact_short(video_id: int, fact: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Edit a Short's YouTube title / description before publishing."""
    from ..services.fact_shorts import find_short

    v, lesson = await _load_lesson(db, video_id)
    short = find_short(lesson, fact)
    if not short:
        raise HTTPException(status_code=404, detail="No Short for this fact yet")
    if "title" in payload:
        title = " ".join(str(payload["title"] or "").split())[:100]
        if not title:
            raise HTTPException(status_code=400, detail="Title can't be empty")
        short["title"] = title
    if "description" in payload:
        short["description"] = str(payload["description"] or "").strip()[:1500]
    v.lesson = json.dumps(lesson, ensure_ascii=False)
    await db.commit()
    return {"fact": fact, "title": short["title"], "description": short.get("description") or ""}


@router.get("/{video_id}/lesson/qbank.pdf")
async def lesson_qbank_pdf(video_id: int, db: AsyncSession = Depends(get_db)):
    """The question bank PDF — upload this file to your store product."""
    from ..services.lesson_notes import build_qbank_pdf, qbank_filename

    v, lesson = await _load_lesson(db, video_id)
    if not isinstance(lesson.get("qbank"), dict):
        raise HTTPException(status_code=404, detail="No question bank yet — generate it first")
    channel = await db.get(Channel, v.channel_id)
    url = (await _youtube_url_map(db, [v.id])).get(v.id)
    try:
        pdf = await asyncio.to_thread(build_qbank_pdf, lesson, lesson["qbank"], channel.name if channel else "", url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{qbank_filename(lesson)}"'})


@router.patch("/{video_id}/lesson/qbank-link")
async def set_lesson_qbank_link(video_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Save the store product link (Instamojo, Gumroad…) where students buy the PDF."""
    import re as _re

    v, lesson = await _load_lesson(db, video_id)
    url = str(payload.get("url") or "").strip()
    if url and not _re.fullmatch(r"https://[^\s<>\"']{4,500}", url):
        raise HTTPException(status_code=400, detail="Paste the full https:// product link")
    if url:
        lesson["qbank_url"] = url
    else:
        lesson.pop("qbank_url", None)
    v.lesson = json.dumps(lesson, ensure_ascii=False)
    await db.commit()
    return {"store_url": url or None}


@router.patch("/{video_id}/lesson/item")
async def patch_lesson_item(video_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Correct one board line (show / note) after review. Re-checks the maths
    and clears the slides that display this line so they get redrawn."""
    from ..services.lesson_slides import math_ok
    from ..services.math_check import check_lesson

    v, lesson = await _load_lesson(db, video_id)
    try:
        si, ii = int(payload.get("slide")), int(payload.get("item"))
        item = lesson["slides"][si]["items"][ii]
    except (TypeError, ValueError, IndexError, KeyError):
        raise HTTPException(status_code=400, detail="slide/item not found")
    if "show" in payload:
        show = str(payload["show"] or "").strip().strip("$").strip()
        if not show:
            raise HTTPException(status_code=400, detail="Board line can't be empty")
        if item["kind"] == "math":
            if not math_ok(f"${show}$"):
                raise HTTPException(status_code=400, detail="This LaTeX can't be drawn — check braces and commands")
            show = f"${show}$"
        item["show"] = show
    if "note" in payload:
        item["note"] = str(payload["note"] or "").strip()
    await asyncio.to_thread(check_lesson, lesson)
    v.lesson = json.dumps(lesson, ensure_ascii=False)
    # Every board state from this item onwards shows the line: redraw those.
    scenes = (await db.execute(select(Scene).where(Scene.video_id == v.id, Scene.slide.isnot(None)))).scalars().all()
    cleared = 0
    for sc in scenes:
        try:
            spec = json.loads(sc.slide)
        except Exception:
            continue
        if int(spec.get("slide", -1)) == si and int(spec.get("reveal", 0)) >= ii + 1:
            sc.visual_url = None
            sc.visual_type = None
            cleared += 1
    if cleared and v.status == "visuals_ready":
        v.status = "voiced"
    await db.commit()
    return {**_lesson_check_payload(lesson), "cleared": cleared}


@router.patch("/{video_id}", response_model=VideoOut)
async def patch_video(video_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    if "overlay_type" in payload and payload["overlay_type"] not in (None, "", "static", "scroll"):
        raise HTTPException(status_code=400, detail="overlay_type must be 'static' or 'scroll'")
    if "overlay_position" in payload and payload["overlay_position"] not in (None, "", "bottom-right", "bottom-left", "top-right", "top-left"):
        raise HTTPException(status_code=400, detail="overlay_position is invalid")
    if "music_volume" in payload and payload["music_volume"] is not None:
        try:
            payload["music_volume"] = max(0.0, min(1.0, float(payload["music_volume"])))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="music_volume must be a number 0..1")
    if "overlay_playlist" in payload:
        try:
            payload["overlay_playlist"] = normalize_playlist_raw(payload["overlay_playlist"])
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)[:300])
    lesson_changes = {}
    if "lesson_theme" in payload and v.kind == "lesson":
        if payload["lesson_theme"] not in ("whiteboard", "board", "colour", "pictures"):
            raise HTTPException(status_code=400, detail="lesson_theme must be 'whiteboard', 'board', 'colour' or 'pictures'")
        if payload["lesson_theme"] == "pictures" and (json.loads(v.lesson or "{}") or {}).get("format") != "facts":
            raise HTTPException(status_code=400, detail="Full-screen pictures is for Facts videos")
        lesson_changes["theme"] = payload["lesson_theme"]
    if "lesson_pause" in payload and v.kind == "lesson":
        from ..services.lesson_slides import PAUSE_LEVELS

        if payload["lesson_pause"] not in PAUSE_LEVELS:
            raise HTTPException(status_code=400, detail="lesson_pause must be off, short, normal or long")
        try:
            pdata = json.loads(v.lesson or "{}") or {}
        except Exception:
            pdata = {}
        pdata["pause"] = payload["lesson_pause"]  # applied at the next render
        v.lesson = json.dumps(pdata, ensure_ascii=False)
    if "lesson_teacher" in payload and v.kind == "lesson":
        if payload["lesson_teacher"] not in ("female", "male", "none"):
            raise HTTPException(status_code=400, detail="lesson_teacher must be 'female', 'male' or 'none'")
        lesson_changes["teacher"] = payload["lesson_teacher"]
    if "lesson_voice" in payload and v.kind == "lesson":
        from ..services.lesson_slides import clean_voice

        new_voice = clean_voice(payload["lesson_voice"]) if payload["lesson_voice"] else None
        if payload["lesson_voice"] and not new_voice:
            raise HTTPException(status_code=400, detail="lesson_voice must be {model: 'bulbul:v3'|'bulbul:v4-flash', id: speaker} or null")
        try:
            vdata = json.loads(v.lesson or "{}") or {}
        except Exception:
            vdata = {}
        if clean_voice(vdata.get("voice")) != new_voice:
            if new_voice:
                vdata["voice"] = new_voice
            else:
                vdata.pop("voice", None)
            v.lesson = json.dumps(vdata, ensure_ascii=False)
            # Every scene speaks in the teacher's voice; old audio is in the old voice.
            await db.execute(
                update(Scene).where(Scene.video_id == v.id,
                                    or_(Scene.motion.is_(None), Scene.motion != "host"))  # keep the creator's clips
                .values(voice_id=new_voice["id"] if new_voice else None,
                        tts_model=new_voice["model"] if new_voice else None,
                        tts_pace=new_voice.get("pace") if new_voice else None,
                        audio_url=None, audio_duration=None)
            )
            if v.status in ("voiced", "visuals_ready"):
                v.status = "scripted"
    if lesson_changes:
        try:
            data = json.loads(v.lesson or "{}") or {}
        except Exception:
            data = {}
        # "none" and a missing key both mean no teacher (older lessons).
        current = {"theme": data.get("theme") or "whiteboard",
                   "teacher": data.get("teacher") if data.get("teacher") in ("female", "male") else "none"}
        if any(current[k] != val for k, val in lesson_changes.items()):
            data.update(lesson_changes)
            v.lesson = json.dumps(data, ensure_ascii=False)
            # Slides must be redrawn in the new style (free, instant).
            await db.execute(
                update(Scene).where(Scene.video_id == v.id, Scene.slide.isnot(None))
                .values(visual_url=None, visual_type=None)
            )
            if v.status in ("visuals_ready",):
                v.status = "voiced"
    for field in ("script", "title", "description", "tags", "music_volume", "music_enabled", "overlay_type", "overlay_text", "overlay_position", "overlay_playlist"):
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


@router.post("/{video_id}/scenes", response_model=SceneOut, status_code=201)
async def add_scene(video_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Insert a new blank scene after `after_scene_id` (or at the end); renumbers the rest."""
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    result = await db.execute(select(Scene).where(Scene.video_id == video_id).order_by(Scene.order))
    scenes = list(result.scalars().all())
    idx = len(scenes)
    after_id = payload.get("after_scene_id")
    if after_id:
        for i, s in enumerate(scenes):
            if s.id == int(after_id):
                idx = i + 1
                break
    for s in reversed(scenes[idx:]):
        s.order += 1
    new_scene = Scene(
        video_id=video_id,
        order=idx + 1,
        narration=str(payload.get("narration") or ""),
        visual_prompt=str(payload.get("visual_prompt") or "") or None,
        motion=payload.get("motion") or None,
        visual_kind=payload.get("visual_kind") or None,
    )
    db.add(new_scene)
    await db.commit()
    await db.refresh(new_scene)
    return new_scene


@router.post("/{video_id}/overlay-image", response_model=VideoOut)
async def upload_video_overlay_image(
    video_id: int, file: UploadFile = File(...), db: AsyncSession = Depends(get_db)
):
    """Upload this video's static overlay (ad/promo) image."""
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise HTTPException(status_code=400, detail=f"Unsupported image type: {ext or '(none)'}")
    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image too large (max 10 MB)")
    key = f"videos/{v.id}/overlay-{__import__('uuid').uuid4().hex[:8]}{ext}"
    v.overlay_image_url = get_storage().put_bytes(key, data, file.content_type or "image/png")
    await db.commit()
    await db.refresh(v)
    return v


@router.delete("/{video_id}/overlay-image", response_model=VideoOut)
async def delete_video_overlay_image(video_id: int, db: AsyncSession = Depends(get_db)):
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    v.overlay_image_url = None
    await db.commit()
    await db.refresh(v)
    return v


@router.post("/{video_id}/generate-metadata")
async def generate_metadata(video_id: int, db: AsyncSession = Depends(get_db)):
    """Generate viral title options + SEO description/hashtags (not auto-applied)."""
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    channel = await db.get(Channel, v.channel_id)
    try:
        result = await generate_seo_metadata(
            topic=v.topic,
            script=v.script or "",
            language=video_language(v, channel.language if channel else None),
            channel_name=channel.name if channel else "",
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e)[:300])
    return result.model_dump()


@router.post("/{video_id}/generate-thumbnail", response_model=VideoOut)
async def generate_thumbnail(video_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Compose a 1280x720 thumbnail: AI/first-visual base + bold title overlay."""
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    prompt = str(payload.get("prompt") or "").strip()
    if v.kind == "lesson" and v.lesson and not prompt:
        # Lessons: exam-style thumbnail (chapter + sub-topic + teacher), free.
        from ..services.lesson_slides import normalize_lesson
        from ..services.lesson_thumb import lesson_thumbnail_for, thumb_text

        data = json.loads(v.lesson or "{}") or {}
        lesson = normalize_lesson(data)
        if "thumb_title" in payload or "thumb_tag" in payload:
            cur = thumb_text(lesson, v.topic or "", v.title or "")
            new = {
                "title": str(payload.get("thumb_title", cur["title"]) or "").strip()[:60] or cur["title"],
                "tag": str(payload.get("thumb_tag", cur["tag"]) or "").strip()[:48],
            }
            data["thumb"] = new
            lesson["thumb"] = new
            v.lesson = json.dumps(data, ensure_ascii=False)
        ch = await db.get(Channel, v.channel_id)
        try:
            if lesson.get("format") == "story":
                from ..services.series import story_thumbnail

                thumb = await story_thumbnail(db, v, get_storage())
            else:
                thumb = lesson_thumbnail_for(lesson, v.topic or "", v.title or "", ch.name if ch else "",
                                             channel=ch, storage=get_storage(), seed=int(payload.get("seed") or v.id))
        except Exception as e:
            raise HTTPException(status_code=502, detail=str(e)[:300])
        if thumb:
            key = f"videos/{v.id}/thumbnail.jpg"
            v.thumbnail_url = get_storage().put_bytes(key, thumb, "image/jpeg")
            await db.commit()
            await db.refresh(v)
            return v
    try:
        if prompt:
            ch = await db.get(Channel, v.channel_id)
            enriched = build_visual_prompt(
                prompt,
                topic_anchor=v.title or v.topic or "",
                channel_style=(getattr(ch, "visual_style_prompt", None) or ""),
                style_image_desc=(getattr(ch, "style_image_desc", None) or ""),
            )
            base = await generate_base_image(enriched)
        else:
            result = await db.execute(
                select(Scene)
                .where(Scene.video_id == video_id, Scene.visual_url.is_not(None))
                .order_by(Scene.order)
                .limit(1)
            )
            scene = result.scalar_one_or_none()
            if not scene:
                raise HTTPException(
                    status_code=400,
                    detail="No scene visual yet — fetch/generate a visual first, or enter a thumbnail prompt",
                )
            key = scene.visual_url.split("/files/", 1)[-1] if "/files/" in scene.visual_url else scene.visual_url.lstrip("/")
            base = get_storage().read_bytes(key)
        thumb = await compose_thumbnail(base, v.title or v.topic)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)[:300])
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e)[:300])
    key = f"videos/{v.id}/thumbnail.jpg"
    v.thumbnail_url = get_storage().put_bytes(key, thumb, "image/jpeg")
    await db.commit()
    await db.refresh(v)
    return v


@router.post("/{video_id}/overlay-quick", status_code=202)
async def overlay_quick(video_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Apply/remove the ad playlist on rendered MP4s — no full re-render.

    action=apply burns the effective playlist (video > channel) onto final+short
    in one encode pass (audio copied); first apply keeps clean masters.
    action=remove restores clean masters instantly (409 if none saved yet —
    ads burned during a full render need a re-render with overlay off).
    """
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    if not v.final_url:
        raise HTTPException(status_code=409, detail="Generate the video first, then apply ads quickly")
    action = str(payload.get("action") or payload.get("mode") or "apply").strip().lower()
    if action not in ("apply", "remove"):
        raise HTTPException(status_code=400, detail="action must be 'apply' or 'remove'")
    if action == "apply":
        from ..services.overlay import effective_items

        channel = await db.get(Channel, v.channel_id)
        if not effective_items(v, channel):
            raise HTTPException(
                status_code=400,
                detail="No ads configured — set an overlay playlist first (Output tab or channel settings)",
            )
    job_id = await enqueue_job(video_id, "overlay", arg=action)
    return {"job_id": job_id, "status": "queued", "action": action}


@router.post("/{video_id}/remix-music", status_code=202)
async def remix_music(video_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Quick soundtrack swap on the rendered MP4s — no full re-render.

    action=add (default): rebuild audio from scene voices + current music
    track (video > channel) looped/ducked. action=remove: voice-only mix.
    """
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    if not v.final_url:
        raise HTTPException(status_code=409, detail="Generate the video first, then remix its music")
    action = str(payload.get("action") or payload.get("mode") or "add").strip().lower()
    if action not in ("add", "remove"):
        raise HTTPException(status_code=400, detail="action must be 'add' or 'remove'")
    if action == "add":
        if v.music_enabled is False:
            raise HTTPException(status_code=400, detail="Music is turned off for this video — enable it in the Generate Video dialog or Output tab first")
        channel = await db.get(Channel, v.channel_id)
        if not v.music_url and not (channel and channel.music_url):
            raise HTTPException(
                status_code=400,
                detail="No music track set — upload/fetch/generate one first (Output tab or channel page)",
            )
    job_id = await enqueue_job(video_id, "remix", arg=action)
    return {"job_id": job_id, "status": "queued", "action": action}


@router.delete("/{video_id}", status_code=204)
async def delete_video(video_id: int, db: AsyncSession = Depends(get_db)):
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    # Publication rows reference the video without ON DELETE CASCADE; remove
    # them first or deleting a published video fails (the YouTube upload
    # itself is untouched).
    await db.execute(delete(Publication).where(Publication.video_id == video_id))
    await db.execute(delete(Scene).where(Scene.video_id == video_id))
    await db.execute(delete(Job).where(Job.video_id == video_id))
    await db.delete(v)
    await db.commit()
    # Then remove its stored files (voice, visuals, renders, thumbnail, subs).
    # Everything a video creates lives under videos/{id}/; channel-level files
    # (music, style image, ad image) are shared and stay. Best effort: the
    # video is already gone from the studio if storage cleanup fails.
    try:
        n = await asyncio.to_thread(get_storage().delete_prefix, f"videos/{int(video_id)}/")
        log.info("deleted video %s: removed %s stored file(s)", video_id, n)
    except Exception as e:  # noqa: BLE001
        log.warning("deleted video %s but storage cleanup failed: %s", video_id, e)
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
    from ..services.elevenlabs_tts import clean_voice_id, tts_model_ok

    model = payload.get("tts_model") or None
    if not tts_model_ok(model):
        raise HTTPException(status_code=400, detail="tts_model must be 'bulbul:v3', 'bulbul:v4-flash' or 'elevenlabs:<model>'")
    pace = payload.get("tts_pace")
    if pace is not None:
        try:
            pace = max(0.5, min(2.0, float(pace)))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="tts_pace must be a number")
    try:
        voice_id = clean_voice_id(payload.get("voice_id"), model)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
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
    job_id = await enqueue_job(video_id, "slides" if v.kind == "lesson" else "visual")
    return {"job_id": job_id, "status": "queued"}


@router.post("/{video_id}/generate-visuals", status_code=202)
async def generate_visuals(video_id: int, db: AsyncSession = Depends(get_db)):
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    job_id = await enqueue_job(video_id, "slides" if v.kind == "lesson" else "visual_ai")
    return {"job_id": job_id, "status": "queued"}


@router.post("/{video_id}/voice", status_code=202)
async def voice_video(video_id: int, db: AsyncSession = Depends(get_db)):
    v = await db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    job_id = await enqueue_job(video_id, "voice")
    return {"job_id": job_id, "status": "queued"}


@router.post("/{video_id}/render", status_code=202)
async def render_video(video_id: int, payload: dict | None = None, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Video).where(Video.id == video_id).options(selectinload(Video.scenes))
    )
    v = result.scalar_one_or_none()
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")

    # Refuse if any scene lacks audio or visual — say exactly which ones.
    scenes = sorted(v.scenes, key=lambda s: s.order or 0)
    if not scenes:
        raise HTTPException(status_code=409, detail="This video has no scenes yet.")
    no_voice = [str(s.order) for s in scenes if not s.audio_url]
    no_visual = [str(s.order) for s in scenes if not s.visual_url]
    if no_voice or no_visual:
        parts = []
        if no_voice:
            parts.append(f"voice is not generated for scene {', '.join(no_voice)}")
        if no_visual:
            parts.append(f"visuals are not generated for scene {', '.join(no_visual)}")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Can't generate the video yet: " + "; ".join(parts) + ".",
        )

    opts = payload or {}
    render_opts: dict = {}
    if opts.get("social_shots"):
        try:
            shots_count = int(opts.get("shots_count") or 0)
        except (TypeError, ValueError):
            shots_count = 0
        render_opts.update(
            {
                "social_shots": True,
                "shots_count": shots_count,
                "burn_part_label": opts.get("burn_part_label", True) is not False,
            }
        )
    if opts.get("burn_subs") is True:
        render_opts["burn_subs"] = True
    arg = json.dumps(render_opts) if render_opts else None
    job_id = await enqueue_job(video_id, "render", arg=arg)
    return {"job_id": job_id, "status": "queued"}