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
from ..models import Channel, PlatformConnection, Publication, Video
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
    """Queue a YouTube upload of the video's final.mp4 (privacy: private|unlisted|public)."""
    opts = payload or {}
    privacy = str(opts.get("privacy") or "private")
    if privacy not in ("private", "unlisted", "public"):
        raise HTTPException(status_code=400, detail="privacy must be private, unlisted or public")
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
                Publication.status.in_(["queued", "uploading"]),
            )
        )
    ).scalars().first()
    if active is not None:
        raise HTTPException(status_code=409, detail="A publish is already in progress for this video")
    pub = Publication(
        video_id=video.id, connection_id=conn.id, platform="youtube",
        asset_kind="video", privacy=privacy, status="queued",
    )
    db.add(pub)
    await db.commit()
    await db.refresh(pub)
    _cat = str(opts.get("category_id") or "24")
    arg = json.dumps({
        "privacy": privacy,
        "publication_id": pub.id,
        "title": str(opts.get("title") or ""),
        "description": str(opts.get("description") or ""),
        "tags": opts.get("tags") if isinstance(opts.get("tags"), list) else None,
        "made_for_kids": opts.get("made_for_kids") is True,
        "category_id": _cat if _cat.isdigit() else "24",
        "thumbnail_choice": str(opts.get("thumbnail_choice") or "generated"),
    })
    job_id = await enqueue_job(video.id, "publish", arg=arg)
    pub.job_id = job_id
    await db.commit()
    return {"job_id": job_id, "status": "queued", "publication_id": pub.id}


@router.get("/video/{video_id}/status")
async def publish_status(video_id: int, db: AsyncSession = Depends(get_db)):
    # Reconcile orphans: queued/uploading rows untouched for over an hour with
    # no external id are from interrupted workers — mark failed so the UI and
    # the duplicate-active guard don't wedge forever.
    from datetime import datetime, timedelta, timezone

    stale = (
        await db.execute(
            select(Publication).where(
                Publication.video_id == video_id,
                Publication.status.in_(["queued", "uploading"]),
                Publication.external_id.is_(None),
            )
        )
    ).scalars().all()
    now = datetime.now(timezone.utc)
    changed = False
    for p in stale:
        touched = p.updated_at or p.created_at
        if touched is not None and now - touched > timedelta(hours=1):
            p.status = "failed"
            p.error = "Orphaned: upload worker interrupted — please retry publishing"
            changed = True
    if changed:
        await db.commit()
    rows = (
        await db.execute(
            select(Publication)
            .where(Publication.video_id == video_id)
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
            "status": p.status,
            "error": p.error,
            "created_at": p.created_at,
        }
        for p in rows
    ]
