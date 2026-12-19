"""Web series: create a series (Claude bible + voices + portraits), make
episodes one click each (script → voice → drama cards → render, by itself),
and join a week's episodes into the Sunday movie."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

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


def _video_row(v: Video, jobs: dict[int, Job]) -> dict:
    j = jobs.get(v.id)
    return {
        "id": v.id, "episode_no": v.episode_no, "title": v.title or v.topic, "status": v.status,
        "final_url": v.final_url, "thumbnail_url": v.thumbnail_url, "kind": v.kind,
        "job": {"type": j.type, "status": j.status, "progress": j.progress, "error": j.error} if j else None,
    }


@router.get("/genres")
async def genres():
    return {"genres": GENRES, "minutes": list(MINUTES), "min_minutes": MIN_MINUTES, "max_minutes": MAX_MINUTES,
            "episodes_per_week": EPISODES_PER_WEEK}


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
    setup = await db.get(Job, s.job_id) if s.job_id else None
    eps = [v for v in vids if v.episode_no]
    next_no = max([v.episode_no for v in eps] or [0]) + 1
    plan = episode_plan(b, next_no)
    return {
        **series_payload(s, b),
        "episodes": [_video_row(v, jobs) for v in eps],
        "movies": [_video_row(v, jobs) for v in vids if not v.episode_no],
        "setup_job": {"status": setup.status, "progress": setup.progress, "error": setup.error,
                      "log": (setup.log or "")[-1500:]} if setup else None,
        "next_episode": next_no, "next_plan": plan,
        "summaries": b.get("summaries") or {},
        "voices": voice_options(s.language),
    }


@router.patch("/{series_id}/characters/{cid}")
async def edit_character(series_id: int, cid: str, payload: dict, db: AsyncSession = Depends(get_db)):
    """Change a character's name or voice ({model, id}). Applies to episodes written from now on."""
    s = await _get(db, series_id)
    b = load_bible(s.bible)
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
        c["voice"] = {"model": "bulbul:v4-flash" if "_" in vid else "bulbul:v3", "id": vid}
    if "look" in payload:
        c["look"] = str(payload["look"] or "")[:400]
    s.bible = dump_bible(b)
    await db.commit()
    return {k: c.get(k) for k in ("id", "name", "voice", "look")}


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
