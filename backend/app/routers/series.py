"""Web series: create a series (Claude bible + voices + portraits), make
episodes one click each (script → voice → drama cards → render, by itself),
and join a week's episodes into the Sunday movie."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..db import get_db
from ..models import Channel, Job, Series, Video
from ..queue import enqueue_job
from ..services.series import (EPISODES_PER_WEEK, GENRES, MAX_MINUTES, MIN_MINUTES, MINUTES, dump_bible, episode_plan, find_char, lang_key,
                               load_bible, series_payload, voice_options)

router = APIRouter(prefix="/series", tags=["series"])

WPM = {"en": 140, "te": 105}


def _words(language: str, minutes: int) -> int:
    return int(WPM[lang_key(language)] * minutes)


async def _get(db: AsyncSession, series_id: int) -> Series:
    s = await db.get(Series, series_id)
    if not s:
        raise HTTPException(status_code=404, detail="Series not found")
    return s


async def _episodes(db: AsyncSession, series_id: int) -> list[Video]:
    return (await db.execute(
        select(Video).where(Video.series_id == series_id).order_by(Video.episode_no.nulls_last(), Video.id)
    )).scalars().all()


_VISUAL_NOTE_MARKS = ("Visuals:", "Talking video", "clip failed", "Shot skipped")


def _visual_notes(job: Job | None) -> list[str]:
    """The slides-job log lines that explain how the episode's visuals were made."""
    lines = [ln for ln in (job.log or "").splitlines() if any(m in ln for m in _VISUAL_NOTE_MARKS)] if job else []
    return [ln[:300] for ln in lines[-4:]]


def _video_row(v: Video, jobs: dict[int, Job], clips: dict[int, int] | None = None,
               slides: dict[int, Job] | None = None) -> dict:
    j = jobs.get(v.id)
    sj = (slides or {}).get(v.id)
    return {
        "id": v.id, "episode_no": v.episode_no, "title": v.title or v.topic, "status": v.status,
        "final_url": v.final_url, "thumbnail_url": v.thumbnail_url, "kind": v.kind,
        "job": {"type": j.type, "status": j.status, "progress": j.progress, "error": j.error} if j else None,
        "talk_clips": (clips or {}).get(v.id, 0),
        "visual_notes": _visual_notes(sj),
    }


@router.get("/genres")
async def genres():
    return {"genres": GENRES, "minutes": list(MINUTES), "min_minutes": MIN_MINUTES, "max_minutes": MAX_MINUTES,
            "episodes_per_week": EPISODES_PER_WEEK}


@router.post("/story-ideas")
async def story_ideas(payload: dict, db: AsyncSession = Depends(get_db)):
    """✨ Viral story ideas from Claude for the picked language + genres. New
    ones every call: ideas already shown and existing series are avoided."""
    from ..services.claude_client import suggest_story_ideas

    language = "en-IN" if str(payload.get("language") or "").startswith("en") else "te-IN"
    picked = [g for g in (payload.get("genres") or []) if g in GENRES][:3]
    try:
        minutes = max(MIN_MINUTES, min(MAX_MINUTES, int(payload.get("episode_minutes") or 18)))
    except (TypeError, ValueError):
        minutes = 18
    avoid = [str(a) for a in (payload.get("avoid") or []) if a][:30]
    for s in (await db.execute(select(Series).order_by(Series.id.desc()).limit(20))).scalars():
        avoid.append(" — ".join(x for x in (s.title, s.idea) if x))
    try:
        ideas = await suggest_story_ideas(language, picked, minutes, avoid)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Could not get ideas: {str(e)[:200]}")
    return {"ideas": [i.model_dump() for i in ideas]}


@router.get("")
async def list_series(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(Series).order_by(Series.created_at.desc()))).scalars().all()
    out = []
    for s in rows:
        b = load_bible(s.bible)
        eps = [v for v in await _episodes(db, s.id) if v.episode_no]
        out.append({**{k: v for k, v in series_payload(s, b).items() if k not in ("characters", "weeks")},
                    "episodes": len(eps), "rendered": sum(1 for v in eps if v.final_url),
                    "characters": len(b.get("characters") or [])})
    return out


@router.post("", status_code=201)
async def create_series(payload: dict, db: AsyncSession = Depends(get_db)):
    """payload: {channel_id, language: te-IN|en-IN, genres: [..], idea, episode_minutes}"""
    ch = await db.get(Channel, int(payload.get("channel_id") or 0))
    if not ch:
        raise HTTPException(status_code=400, detail="Pick a channel")
    language = "en-IN" if str(payload.get("language") or "").startswith("en") else "te-IN"
    genres = [g for g in (payload.get("genres") or []) if g in GENRES][:3]
    if not genres:
        raise HTTPException(status_code=400, detail="Pick at least one genre")
    try:
        minutes = int(payload.get("episode_minutes") or 18)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Episode length must be a number of minutes")
    if not MIN_MINUTES <= minutes <= MAX_MINUTES:
        raise HTTPException(status_code=400, detail=f"Episode length must be {MIN_MINUTES}–{MAX_MINUTES} minutes")
    s = Series(channel_id=ch.id, language=language, genres=",".join(genres),
               idea=str(payload.get("idea") or "").strip()[:2000], episode_minutes=minutes, status="planning",
               title="New series")
    db.add(s)
    await db.commit()
    await db.refresh(s)
    s.job_id = await enqueue_job(None, "series", arg=json.dumps({"series_id": s.id, "action": "setup"}))
    await db.commit()
    return series_payload(s, load_bible(s.bible))


@router.get("/{series_id}")
async def get_series(series_id: int, db: AsyncSession = Depends(get_db)):
    s = await _get(db, series_id)
    b = load_bible(s.bible)
    vids = await _episodes(db, s.id)
    ids = [v.id for v in vids]
    jobs: dict[int, Job] = {}
    if ids:
        for j in (await db.execute(select(Job).where(Job.video_id.in_(ids)).order_by(Job.created_at))).scalars():
            jobs[j.video_id] = j  # latest per video
    clips: dict[int, int] = {}
    slides: dict[int, Job] = {}
    if ids:
        from sqlalchemy import func

        from ..models import Scene

        clips = dict((await db.execute(
            select(Scene.video_id, func.count()).where(Scene.video_id.in_(ids), Scene.visual_type == "video")
            .group_by(Scene.video_id))).all())
        for j in (await db.execute(select(Job).where(Job.video_id.in_(ids), Job.type == "slides")
                                   .order_by(Job.created_at))).scalars():
            slides[j.video_id] = j  # latest slides job per video
    setup = await db.get(Job, s.job_id) if s.job_id else None
    eps = [v for v in vids if v.episode_no]
    next_no = max([v.episode_no for v in eps] or [0]) + 1
    plan = episode_plan(b, next_no)
    return {
        **series_payload(s, b),
        "episodes": [_video_row(v, jobs, clips, slides) for v in eps],
        "movies": [_video_row(v, jobs, clips, slides) for v in vids if not v.episode_no],
        "setup_job": {"status": setup.status, "progress": setup.progress, "error": setup.error,
                      "log": (setup.log or "")[-1500:]} if setup else None,
        "next_episode": next_no, "next_plan": plan,
        "summaries": b.get("summaries") or {},
        "voices": _voice_choices(s, b),
        "elevenlabs_ready": bool(settings.ELEVENLABS_API_KEY),
        "talking_ready": bool(settings.REPLICATE_API_TOKEN) and settings.STORAGE_BACKEND.lower() == "r2",
    }


def _voice_choices(s: Series, b: dict) -> list[dict]:
    if (b.get("voice_provider") or "sarvam") == "elevenlabs":
        return [{"id": v["id"], "gender": v.get("gender") or "?", "name": v.get("name") or v["id"],
                 "age": v.get("age") or "", "accent": v.get("accent") or ""} for v in b.get("el_voices") or []]
    return voice_options(s.language)


def _el_voice(b: dict, vid: str) -> dict:
    from ..services.elevenlabs_tts import PROVIDER_PREFIX

    name = next((v.get("name") for v in b.get("el_voices") or [] if v.get("id") == vid), vid)
    return {"model": PROVIDER_PREFIX + (settings.ELEVENLABS_MODEL or "eleven_v3"), "id": vid, "name": name}


@router.patch("/{series_id}/characters/{cid}")
async def edit_character(series_id: int, cid: str, payload: dict, db: AsyncSession = Depends(get_db)):
    """Change a character's name or voice ({model, id}). Applies to episodes written from now on."""
    s = await _get(db, series_id)
    b = load_bible(s.bible)
    if cid == "narrator":  # only the narrator's voice can change
        vid = str((payload.get("voice") or {}).get("id") or "").strip()
        if not vid or len(vid) > 60:
            raise HTTPException(status_code=400, detail="Pick a voice")
        b["narrator_voice"] = _el_voice(b, vid) if b.get("voice_provider") == "elevenlabs" else \
            {"model": "bulbul:v4-flash" if "_" in vid else "bulbul:v3", "id": vid}
        s.bible = dump_bible(b)
        await db.commit()
        return {"id": "narrator", "voice": b["narrator_voice"]}
    c = find_char(b, cid)
    if not c:
        raise HTTPException(status_code=404, detail="Character not found")
    if "name" in payload:
        name = " ".join(str(payload["name"] or "").split())[:40]
        if not name:
            raise HTTPException(status_code=400, detail="Name can't be empty")
        c["name"] = name
    if "voice" in payload:
        v = payload["voice"] or {}
        vid = str(v.get("id") or "").strip()
        if not vid or len(vid) > 60:
            raise HTTPException(status_code=400, detail="Pick a voice")
        c["voice"] = _el_voice(b, vid) if b.get("voice_provider") == "elevenlabs" else \
            {"model": "bulbul:v4-flash" if "_" in vid else "bulbul:v3", "id": vid}
    if "look" in payload:
        c["look"] = str(payload["look"] or "")[:400]
    s.bible = dump_bible(b)
    await db.commit()
    return {k: c.get(k) for k in ("id", "name", "voice", "look")}


@router.patch("/{series_id}/settings")
async def series_settings(series_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """{voice_provider: "elevenlabs"|"sarvam", talking: bool}. Switching voices
    re-casts every character (applies to episodes voiced from now on / remade)."""
    from ..services.series import assign_elevenlabs_voices, use_sarvam_voices

    s = await _get(db, series_id)
    b = load_bible(s.bible)
    if "talking" in payload:
        want = payload["talking"] is True
        if want and not settings.REPLICATE_API_TOKEN:
            raise HTTPException(status_code=400, detail="Add REPLICATE_API_TOKEN to the Railway worker and api first")
        if want and settings.STORAGE_BACKEND.lower() != "r2":
            raise HTTPException(status_code=400, detail="Talking video needs R2 storage")
        b["talking"] = want
    prov = payload.get("voice_provider")
    if prov in ("elevenlabs", "sarvam") and (prov != (b.get("voice_provider") or "sarvam") or payload.get("recast")):
        if prov == "elevenlabs":
            from ..services.elevenlabs_tts import list_voices

            if not settings.ELEVENLABS_API_KEY:
                raise HTTPException(status_code=400, detail="Add ELEVENLABS_API_KEY to the Railway api and worker first")
            try:
                voices = await list_voices()
            except Exception as e:
                raise HTTPException(status_code=502, detail=str(e)[:300])
            if not voices:
                raise HTTPException(status_code=400, detail="Your ElevenLabs account has no voices — add some in "
                                                            "ElevenLabs → Voices (My Voices) first")
            b["el_voices"] = voices
            for c in b.get("characters") or []:
                c.pop("voice", None)
            assign_elevenlabs_voices(b, voices)
        else:
            use_sarvam_voices(b, s.language)
        b["voice_provider"] = prov
    s.bible = dump_bible(b)
    await db.commit()
    return series_payload(s, b)


@router.post("/{series_id}/characters/{cid}/preview")
async def preview_voice(series_id: int, cid: str, payload: dict | None = None, db: AsyncSession = Depends(get_db)):
    """A short acted sample in this character's voice (or {voice_id} to try another)."""
    import base64

    from ..services import elevenlabs_tts as el
    from ..services.sarvam_tts import synthesize as sarvam

    s = await _get(db, series_id)
    b = load_bible(s.bible)
    c = None if cid == "narrator" else find_char(b, cid)
    if cid != "narrator" and not c:
        raise HTTPException(status_code=404, detail="Character not found")
    voice = dict((b.get("narrator_voice") if cid == "narrator" else c.get("voice")) or {})
    other = str((payload or {}).get("voice_id") or "").strip()
    if other:
        voice = _el_voice(b, other) if b.get("voice_provider") == "elevenlabs" else \
            {"model": "bulbul:v4-flash" if "_" in other else "bulbul:v3", "id": other}
    name = c["name"] if c else ""
    te = lang_key(s.language) == "te"
    if cid == "narrator":
        line = "ఆ రాత్రి... ఆ ఇంట్లో ఏదో జరగబోతోందని ఎవరికీ తెలియదు." if te else \
            "That night... nobody in the house knew what was about to happen."
    else:
        line = (f"[laughs] నా పేరు {name}! [sighs] నిజం చెప్పాలంటే... నాకు ఈ రోజు చాలా కోపంగా ఉంది!" if te else
                f"[laughs] I'm {name}! [sighs] Honestly... today I'm really, really angry!")
    try:
        if el.is_elevenlabs(voice.get("model")):
            wav = await el.synthesize(line, voice.get("id") or "", s.language, voice.get("model"))
        else:
            wav = await sarvam(el.strip_tags(line), language=s.language, voice_id=voice.get("id") or None,
                               model=voice.get("model") or None)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e)[:400])
    return {"audio_base64": base64.b64encode(wav).decode(), "content_type": "audio/wav"}


@router.post("/{series_id}/episodes/{video_id}/remake", status_code=202)
async def remake_episode(series_id: int, video_id: int, db: AsyncSession = Depends(get_db)):
    """Same script, new performance: re-voice every line with the series'
    current voices, redo the visuals (talking video if on) and render again."""
    from sqlalchemy.orm import selectinload

    from ..models import Scene
    from ..services.lesson_slides import normalize_lesson
    from ..services.series import unit_voice

    s = await _get(db, series_id)
    b = load_bible(s.bible)
    v = (await db.execute(select(Video).where(Video.id == video_id).options(selectinload(Video.scenes)))).scalar_one_or_none()
    if not v or v.series_id != s.id or not v.episode_no:
        raise HTTPException(status_code=404, detail="Episode not found in this series")
    busy = (await db.execute(select(Job).where(Job.video_id == v.id, Job.status.in_(("queued", "running"))))).scalars().first()
    if busy:
        raise HTTPException(status_code=409, detail=f"This episode is busy ({busy.type}) — wait for it to finish")
    lesson = normalize_lesson(v.lesson)
    for sc in v.scenes:
        try:
            spec = json.loads(sc.slide) if sc.slide else {}
            si, rv = int(spec.get("slide", 0)), int(spec.get("reveal", 0))
            sl = lesson["slides"][si]
            it = sl["items"][rv - 1] if rv > 0 else {}
            unit = {"char": it.get("char") or "narrator", "emotion": it.get("emotion") or ("serious" if rv == 0 else "calm")}
        except Exception:
            continue
        vo = unit_voice(b, unit, s.language)
        sc.voice_id, sc.tts_model, sc.tts_pace = vo.get("id"), vo.get("model"), vo.get("pace")
        sc.audio_url, sc.audio_duration = None, None
        sc.visual_url, sc.sub_visuals = None, None
        sc.slide = json.dumps({"slide": si, "reveal": rv})
    for sl in lesson["slides"]:
        sl.pop("shots", None)  # new faces/voices -> new shots
    lesson["auto_make"] = True
    v.lesson = json.dumps(lesson, ensure_ascii=False)
    v.status = "scripted"
    await db.commit()
    job_id = await enqueue_job(v.id, "voice")
    return {"job_id": job_id}


@router.post("/{series_id}/episodes/{video_id}/redo-video", status_code=202)
async def redo_episode_video(series_id: int, video_id: int, db: AsyncSession = Depends(get_db)):
    """Keep every voice line exactly as it is; only redo the visuals (talking
    video if on) and render again. Cheaper than Remake and keeps the takes."""
    from sqlalchemy.orm import selectinload

    from ..services.lesson_slides import normalize_lesson

    s = await _get(db, series_id)
    v = (await db.execute(select(Video).where(Video.id == video_id).options(selectinload(Video.scenes)))).scalar_one_or_none()
    if not v or v.series_id != s.id or not v.episode_no:
        raise HTTPException(status_code=404, detail="Episode not found in this series")
    busy = (await db.execute(select(Job).where(Job.video_id == v.id, Job.status.in_(("queued", "running"))))).scalars().first()
    if busy:
        raise HTTPException(status_code=409, detail=f"This episode is busy ({busy.type}) — wait for it to finish")
    scenes = [sc for sc in v.scenes if sc.slide]
    if not scenes:
        raise HTTPException(status_code=400, detail="This episode has no scenes yet — use ♻ Remake")
    if any(not sc.audio_url for sc in scenes):
        raise HTTPException(status_code=400, detail="Some lines have no voice yet — use ♻ Remake to voice them first")
    for sc in scenes:
        try:
            spec = json.loads(sc.slide)
            sc.slide = json.dumps({"slide": int(spec.get("slide", 0)), "reveal": int(spec.get("reveal", 0))})
        except Exception:
            pass
        sc.visual_url, sc.sub_visuals = None, None
    lesson = normalize_lesson(v.lesson)
    for sl in lesson["slides"]:
        sl.pop("shots", None)  # fresh character shots for the new clips
    lesson["auto_make"] = True  # slides -> render by itself
    v.lesson = json.dumps(lesson, ensure_ascii=False)
    v.status = "voiced"
    await db.commit()
    job_id = await enqueue_job(v.id, "slides")
    return {"job_id": job_id}


@router.post("/{series_id}/portraits", status_code=202)
async def remake_portraits(series_id: int, payload: dict | None = None, db: AsyncSession = Depends(get_db)):
    """(Re)make portraits: {char: id, fresh: true} = a new face for that character;
    {} = every missing portrait."""
    s = await _get(db, series_id)
    if s.job_id:
        j = await db.get(Job, s.job_id)
        if j and j.status in ("queued", "running"):
            raise HTTPException(status_code=409, detail="The series is still being set up")
    opts = payload or {}
    s.job_id = await enqueue_job(None, "series", arg=json.dumps({
        "series_id": s.id, "action": "portraits", "char": opts.get("char"), "fresh": opts.get("fresh") is True}))
    await db.commit()
    return {"job_id": s.job_id}


@router.post("/{series_id}/episodes", status_code=201)
async def make_episodes(series_id: int, payload: dict | None = None, db: AsyncSession = Depends(get_db)):
    """Create the next episode(s) — {count: 1-6}. Each one writes, voices, draws and
    renders by itself; review it before scheduling."""
    s = await _get(db, series_id)
    b = load_bible(s.bible)
    if not b.get("characters"):
        raise HTTPException(status_code=409, detail="The series isn't ready yet — wait for the characters")
    count = max(1, min(EPISODES_PER_WEEK, int((payload or {}).get("count") or 1)))
    eps = [v for v in await _episodes(db, s.id) if v.episode_no]
    busy = [v for v in eps if v.status in ("draft", "scripting")]
    if busy and count > 1:
        raise HTTPException(status_code=409, detail="Wait until the episode being written is done")
    start = max([v.episode_no for v in eps] or [0]) + 1
    made = []
    for n in range(start, start + count):
        plan = episode_plan(b, n) or {}
        v = Video(
            channel_id=s.channel_id, kind="lesson", series_id=s.id, episode_no=n, status="draft",
            topic=f"{b.get('title') or s.title} — Episode {n}" + (f": {plan['title']}" if plan.get("title") else ""),
            target_words=_words(s.language, s.episode_minutes),
            lesson=json.dumps({"format": "story", "theme": "pictures", "language": s.language, "series_id": s.id,
                               "episode": n, "auto_make": True, "pause": "short"}),
        )
        db.add(v)
        await db.commit()
        await db.refresh(v)
        await enqueue_job(v.id, "script")
        made.append(v.id)
    return {"videos": made, "first_episode": start}


@router.post("/{series_id}/movie", status_code=201)
async def make_movie(series_id: int, payload: dict | None = None, db: AsyncSession = Depends(get_db)):
    """Join rendered episodes into one 'full movie' video. Default: the latest
    complete week (6 rendered episodes in a row) — or {episodes: [video ids]}."""
    s = await _get(db, series_id)
    b = load_bible(s.bible)
    eps = [v for v in await _episodes(db, s.id) if v.episode_no and v.final_url]
    ids = (payload or {}).get("episodes")
    if ids:
        chosen = [v for v in eps if v.id in set(int(i) for i in ids)]
    else:
        last = max([v.episode_no for v in eps] or [0])
        week_start = ((last - 1) // EPISODES_PER_WEEK) * EPISODES_PER_WEEK + 1 if last else 1
        chosen = [v for v in eps if week_start <= v.episode_no < week_start + EPISODES_PER_WEEK]
    chosen.sort(key=lambda v: v.episode_no)
    if len(chosen) < 2:
        raise HTTPException(status_code=400, detail="Render at least 2 episodes of the week first")
    lo, hi = chosen[0].episode_no, chosen[-1].episode_no
    week = (lo - 1) // EPISODES_PER_WEEK + 1
    te = lang_key(s.language) == "te"
    title = (f"{b.get('title') or s.title} | Full Movie" + (f" | Week {week}" if week > 1 else "")
             + (" | Telugu Web Series" if te else ""))[:100]
    desc = (f"{b.get('logline') or ''}\n\n" + ("ఈ వారం episodes అన్నీ ఒకే movie గా — " if te else
                                               "All of this week's episodes as one movie — ")
            + f"Episodes {lo}–{hi}.").strip()
    tags = sorted({t for v in chosen for t in (v.tags or [])})[:30]
    movie = Video(channel_id=s.channel_id, kind="movie", series_id=s.id, status="rendering", topic=title,
                  title=title, description=desc, tags=tags or None, target_words=0)
    db.add(movie)
    await db.commit()
    await db.refresh(movie)
    job_id = await enqueue_job(movie.id, "movie", arg=json.dumps({"episodes": [v.id for v in chosen]}))
    return {"video_id": movie.id, "job_id": job_id, "episodes": [v.episode_no for v in chosen]}


@router.delete("/{series_id}", status_code=204)
async def delete_series(series_id: int, db: AsyncSession = Depends(get_db)):
    """Delete the series plan. Its episode videos stay in Videos (unlinked)."""
    s = await _get(db, series_id)
    for v in await _episodes(db, s.id):
        v.series_id = None
    await db.delete(s)
    await db.commit()
