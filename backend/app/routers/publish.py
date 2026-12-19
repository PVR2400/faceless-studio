"""Publishing router: platform connections (OAuth) + publish triggers."""
from __future__ import annotations

import json
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..db import get_db
from ..models import Channel, Job, PlatformConnection, Publication, Video
from ..queue import enqueue_job
from ..services import token_crypto, youtube_pub

router = APIRouter(prefix="/publish", tags=["publish"])


def _conn_out(c: PlatformConnection) -> dict:
    return {
        "id": c.id,
        "channel_id": c.channel_id,
        "platform": c.platform,
        "external_id": c.external_id,
        "display_name": c.display_name,
        "has_refresh_token": bool(c.refresh_token_enc),
        "can_upload_captions": youtube_pub.has_captions_scope(c.scopes),
        "token_expires_at": c.token_expires_at,
        "created_at": c.created_at,
        "updated_at": c.updated_at,
    }


@router.get("/connections")
async def list_connections(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(PlatformConnection).order_by(PlatformConnection.channel_id))).scalars().all()
    return [_conn_out(c) for c in rows]


@router.delete("/connections/{connection_id}")
async def delete_connection(connection_id: int, db: AsyncSession = Depends(get_db)):
    c = await db.get(PlatformConnection, connection_id)
    if not c:
        raise HTTPException(status_code=404, detail="Connection not found")
    await db.delete(c)
    await db.commit()
    return {"deleted": connection_id}


@router.get("/youtube/auth-url")
async def youtube_auth_url(channel_id: int, db: AsyncSession = Depends(get_db)):
    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    try:
        url = youtube_pub.auth_url(channel_id)
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"url": url}


@router.get("/youtube/callback")
async def youtube_callback(code: str = "", state: str = "", error: str = "", db: AsyncSession = Depends(get_db)):
    """Google redirects here after consent. Exchange, store encrypted, bounce to web /publish."""
    web = settings.WEB_BASE_URL.rstrip("/")

    def back(params: str) -> RedirectResponse:
        return RedirectResponse(url=f"{web}/publish?{params}", status_code=302)

    if error or not code:
        return back(f"error={quote((error or 'missing code')[:120])}")
    channel_id = youtube_pub.parse_state(state)
    if not channel_id:
        return back("error=invalid%20state")
    ch = await db.get(Channel, channel_id)
    if not ch:
        return back("error=channel%20not%20found")
    try:
        tokens = await youtube_pub.exchange_code(code)
        info = await youtube_pub.fetch_my_channel(tokens.get("access_token") or "")
    except Exception as e:
        return back(f"error={quote(str(e)[:160])}")
    existing = (
        await db.execute(
            select(PlatformConnection).where(
                PlatformConnection.channel_id == channel_id,
                PlatformConnection.platform == "youtube",
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        existing = PlatformConnection(channel_id=channel_id, platform="youtube")
        db.add(existing)
    existing.external_id = info.get("id")
    existing.display_name = info.get("title") or existing.display_name
    existing.access_token_enc = token_crypto.encrypt(tokens.get("access_token"))
    # Refresh token is only returned on first consent (or prompt=consent re-grant);
    # keep the old one if this exchange didn't return a new one.
    if tokens.get("refresh_token"):
        existing.refresh_token_enc = token_crypto.encrypt(tokens["refresh_token"])
    existing.token_expires_at = youtube_pub.expiry_from(tokens.get("expires_in"))
    existing.scopes = tokens.get("scope") or ""
    await db.commit()
    return back(f"connected={channel_id}")


@router.post("/video/{video_id}", status_code=202)
async def publish_video(video_id: int, payload: dict | None = None, db: AsyncSession = Depends(get_db)):
    """Queue a YouTube upload of the video's final.mp4 (privacy: private|unlisted|public).

    Optional publish_at (ISO 8601) schedules it: uploaded private now, YouTube
    makes it public at that time."""
    opts = payload or {}
    privacy = str(opts.get("privacy") or "private")
    if privacy not in ("private", "unlisted", "public"):
        raise HTTPException(status_code=400, detail="privacy must be private, unlisted or public")
    try:
        publish_at = youtube_pub.parse_publish_at(opts.get("publish_at"))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if publish_at is not None:
        privacy = "private"  # YouTube requires private for scheduled videos
    video = await db.get(Video, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    if not video.final_url:
        raise HTTPException(status_code=409, detail="No final video yet — Generate Video first")
    conn = (
        await db.execute(
            select(PlatformConnection).where(
                PlatformConnection.channel_id == video.channel_id,
                PlatformConnection.platform == "youtube",
            )
        )
    ).scalar_one_or_none()
    if not conn:
        raise HTTPException(status_code=400, detail="YouTube is not connected for this channel — connect it on the Publish page")
    # Duplicate-active guard (double-click race previously created two
    # publications + two jobs fighting over the same row).
    active = (
        await db.execute(
            select(Publication).where(
                Publication.video_id == video.id,
                Publication.connection_id == conn.id,
                Publication.asset_kind == "video",
                Publication.status.in_(["queued", "uploading"]),
            )
        )
    ).scalars().first()
    if active is not None:
        raise HTTPException(status_code=409, detail="A publish is already in progress for this video")
    pub = Publication(
        video_id=video.id, connection_id=conn.id, platform="youtube",
        asset_kind="video", privacy=privacy, status="queued",
        publish_at=publish_at,
    )
    db.add(pub)
    await db.commit()
    await db.refresh(pub)
    _cat = str(opts.get("category_id") or "24")
    arg = json.dumps({
        "privacy": privacy,
        "publish_at": publish_at.isoformat() if publish_at else None,
        "publication_id": pub.id,
        "title": str(opts.get("title") or ""),
        "description": str(opts.get("description") or ""),
        "tags": opts.get("tags") if isinstance(opts.get("tags"), list) else None,
        "made_for_kids": opts.get("made_for_kids") is True,
        # Disclosure defaults ON (AI voice/visuals); only an explicit false turns it off.
        "contains_synthetic_media": opts.get("contains_synthetic_media") is not False,
        "captions": opts.get("captions") is not False,
        "category_id": _cat if _cat.isdigit() else "24",
        "thumbnail_choice": str(opts.get("thumbnail_choice") or "generated"),
        # Lessons: add the free notes PDF link as the first description line.
        "notes_link": opts.get("notes_link") is True,
        # Lessons: the paid question bank store link, under the notes line.
        "qbank_link": opts.get("qbank_link") is True,
        # Lessons: chapter timestamps (from slide starts) in the description.
        "chapters": opts.get("chapters") is True,
    })
    job_id = await enqueue_job(video.id, "publish", arg=arg)
    pub.job_id = job_id
    await db.commit()
    return {"job_id": job_id, "status": "queued", "publication_id": pub.id}


@router.post("/video/{video_id}/short/{fact}", status_code=202)
async def publish_fact_short(video_id: int, fact: int, payload: dict | None = None, db: AsyncSession = Depends(get_db)):
    """Queue a YouTube upload of one fact Short (privacy, or publish_at to schedule).
    Its description starts with the link to the full video when that is on YouTube."""
    from ..services.fact_shorts import find_short
    from ..services.lesson_slides import normalize_lesson

    opts = payload or {}
    privacy = str(opts.get("privacy") or "public")
    if privacy not in ("private", "unlisted", "public"):
        raise HTTPException(status_code=400, detail="privacy must be private, unlisted or public")
    try:
        publish_at = youtube_pub.parse_publish_at(opts.get("publish_at"))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if publish_at is not None:
        privacy = "private"
    video = await db.get(Video, video_id)
    if not video or video.kind != "lesson" or not video.lesson:
        raise HTTPException(status_code=404, detail="Video not found")
    lesson = normalize_lesson(video.lesson)
    short = find_short(lesson, fact)
    if not short or not short.get("url") or short.get("status") != "ready":
        raise HTTPException(status_code=409, detail="This Short isn't made yet")
    conn = (
        await db.execute(
            select(PlatformConnection).where(
                PlatformConnection.channel_id == video.channel_id,
                PlatformConnection.platform == "youtube",
            )
        )
    ).scalar_one_or_none()
    if not conn:
        raise HTTPException(status_code=400, detail="YouTube is not connected for this channel — connect it on the Publish page")
    if short.get("pub_id"):
        prev = await db.get(Publication, short["pub_id"])
        if prev is not None and prev.status in ("queued", "uploading"):
            raise HTTPException(status_code=409, detail="This Short is already uploading")
        if prev is not None and prev.status == "done" and opts.get("again") is not True:
            raise HTTPException(status_code=409, detail="This Short is already on YouTube")
    pub = Publication(
        video_id=video.id, connection_id=conn.id, platform="youtube",
        asset_kind="short", privacy=privacy, status="queued", publish_at=publish_at,
    )
    db.add(pub)
    await db.commit()
    await db.refresh(pub)
    short["pub_id"] = pub.id
    short["publish_at"] = publish_at.isoformat() if publish_at else None
    short.pop("yt_url", None)
    video.lesson = json.dumps(lesson, ensure_ascii=False)
    await db.commit()
    arg = json.dumps({
        "short": fact,
        "privacy": privacy,
        "publish_at": publish_at.isoformat() if publish_at else None,
        "publication_id": pub.id,
        "contains_synthetic_media": opts.get("contains_synthetic_media") is not False,
        "made_for_kids": opts.get("made_for_kids") is True,
    })
    job_id = await enqueue_job(video.id, "publish", arg=arg)
    pub.job_id = job_id
    await db.commit()
    return {"job_id": job_id, "status": "queued", "publication_id": pub.id}


async def _valid_access_token(db: AsyncSession, conn: PlatformConnection) -> str | None:
    from datetime import datetime, timezone

    access = token_crypto.decrypt(conn.access_token_enc)
    exp = conn.token_expires_at
    if access and (exp is None or exp > datetime.now(timezone.utc)):
        return access
    refresh = token_crypto.decrypt(conn.refresh_token_enc)
    if not refresh:
        return access
    fresh = await youtube_pub.refresh_access_token(refresh)
    access = fresh.get("access_token")
    conn.access_token_enc = token_crypto.encrypt(access)
    conn.token_expires_at = youtube_pub.expiry_from(fresh.get("expires_in"))
    return access


async def _reconcile_publication(db: AsyncSession, p: Publication, video: Video | None) -> bool:
    """Link a stuck uploading/queued row to the video that actually landed on
    YouTube (worker died before recording the response), else orphan-fail it
    after an hour. Returns True if any field changed."""
    from datetime import datetime, timedelta, timezone

    if p.external_id or p.status not in ("queued", "uploading"):
        return False
    now = datetime.now(timezone.utc)
    touched = p.updated_at or p.created_at
    job = await db.get(Job, p.job_id) if p.job_id else None
    terminal_job = job is None or job.status in ("done", "failed", "cancelled")
    stale = touched is not None and now - touched > timedelta(minutes=15)
    if not (stale or terminal_job):
        return False
    conn = await db.get(PlatformConnection, p.connection_id)
    if conn is None or conn.platform != "youtube":
        return False
    try:
        access = await _valid_access_token(db, conn)
    except Exception:
        access = None
    if access:
        starts = [x for x in (p.created_at, job.created_at if job else None) if x is not None]
        since = (min(starts) - timedelta(minutes=10)) if starts else None
        expected = ((video.title or video.topic or "") if video else "")[:100]
        try:
            found = await youtube_pub.find_recent_upload(access, expected, since=since)
        except Exception:
            found = None
        if found:
            p.external_id = found["id"]
            p.url = f"https://youtu.be/{found['id']}"
            p.status = "done"
            p.error = None
            if job is not None and job.status in ("running", "queued"):
                job.status = "done"
                job.progress = 100
                job.error = None
                job.finished_at = now
            return True
    if touched is not None and now - touched > timedelta(hours=1):
        p.status = "failed"
        p.error = "Orphaned: upload worker interrupted — please retry publishing"
        return True
    return False


@router.get("/video/{video_id}/status")
async def publish_status(video_id: int, db: AsyncSession = Depends(get_db)):
    # Reconcile stuck rows first: link uploads that reached YouTube but whose
    # completion response was lost; orphan-fail rows interrupted long ago.
    from datetime import datetime, timedelta, timezone

    video = await db.get(Video, video_id)
    active = (
        await db.execute(
            select(Publication).where(
                Publication.video_id == video_id,
                Publication.asset_kind == "video",
                Publication.status.in_(["queued", "uploading"]),
                Publication.external_id.is_(None),
            )
        )
    ).scalars().all()
    changed = False
    for p in active:
        try:
            if await _reconcile_publication(db, p, video):
                changed = True
        except Exception:
            continue
    if changed:
        await db.commit()
    rows = (
        await db.execute(
            select(Publication)
            .where(Publication.video_id == video_id, Publication.asset_kind == "video")
            .order_by(Publication.created_at.desc())
            .limit(10)
        )
    ).scalars().all()
    return [
        {
            "id": p.id,
            "platform": p.platform,
            "asset_kind": p.asset_kind,
            "external_id": p.external_id,
            "url": p.url,
            "privacy": p.privacy,
            "publish_at": p.publish_at,
            "status": p.status,
            "error": p.error,
            "created_at": p.created_at,
        }
        for p in rows
    ]
