"""YouTube Data API v3: OAuth exchange/refresh, channel info, resumable upload.

One Google Cloud OAuth client serves all connected channels (each connection
is a separate Google sign-in). Cost: videos.insert = 1600 units/upload;
default project quota 10,000/day covers 5 channels x 1 video/day.
"""
from __future__ import annotations

import json
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

import httpx

from ..config import settings

AUTH_BASE = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
_CHUNK = 8 * 1024 * 1024


def make_state(channel_id: int) -> str:
    return f"{channel_id}:{secrets.token_urlsafe(9)}"


def parse_state(state: str) -> int | None:
    try:
        return int(str(state).split(":", 1)[0])
    except Exception:
        return None


def auth_url(channel_id: int) -> str:
    if not settings.GOOGLE_CLIENT_ID:
        raise RuntimeError("GOOGLE_CLIENT_ID is not configured (Railway env)")
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": make_state(channel_id),
    }
    return f"{AUTH_BASE}?{urlencode(params)}"


async def _token_post(data: dict, _transport=None) -> dict:
    async with httpx.AsyncClient(timeout=60, transport=_transport) as client:
        resp = await client.post(TOKEN_URL, data=data)
        if resp.status_code != 200:
            raise RuntimeError(f"Google token request failed ({resp.status_code}): {resp.text[:300]}")
        return resp.json()


async def exchange_code(code: str, _transport=None) -> dict:
    """Returns token dict with access_token (+refresh_token), expires_in, scope."""
    return await _token_post(
        {
            "code": code,
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": settings.GOOGLE_REDIRECT_URI,
            "grant_type": "authorization_code",
        },
        _transport=_transport,
    )


async def refresh_access_token(refresh_token: str, _transport=None) -> dict:
    return await _token_post(
        {
            "refresh_token": refresh_token,
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "grant_type": "refresh_token",
        },
        _transport=_transport,
    )


def expiry_from(expires_in: int | None) -> datetime | None:
    if not expires_in:
        return None
    return datetime.now(timezone.utc) + timedelta(seconds=int(expires_in) - 60)


async def fetch_my_channel(access_token: str, _transport=None) -> dict:
    """Returns {id, title} of the signed-in YouTube channel."""
    async with httpx.AsyncClient(timeout=60, transport=_transport) as client:
        resp = await client.get(
            "https://youtube.googleapis.com/youtube/v3/channels",
            params={"part": "snippet", "mine": "true"},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if resp.status_code != 200:
            raise RuntimeError(f"YouTube channels.list failed ({resp.status_code}): {resp.text[:300]}")
        items = (resp.json() or {}).get("items") or []
        if not items:
            raise RuntimeError("No YouTube channel found for this Google account (create the channel first)")
        snip = items[0].get("snippet") or {}
        return {"id": items[0].get("id"), "title": snip.get("title") or ""}


async def upload_video(
    file_path: Path,
    access_token: str,
    *,
    title: str,
    description: str = "",
    tags: list[str] | None = None,
    privacy: str = "private",
    category_id: str = "27",
    on_progress=None,
    _transport=None,
) -> dict:
    """Resumable upload. Returns the created video resource (id, snippet...)."""
    total = file_path.stat().st_size
    metadata = {
        "snippet": {
            "title": (title or "Untitled")[:100],
            "description": description or "",
            "tags": [t for t in (tags or []) if t][:50],
            "categoryId": category_id,
        },
        "status": {"privacyStatus": privacy, "madeForKids": False},
    }
    async with httpx.AsyncClient(timeout=300, transport=_transport, follow_redirects=True) as client:
        init = await client.post(
            "https://www.googleapis.com/upload/youtube/v3/videos",
            params={"uploadType": "resumable", "part": "snippet,status"},
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Type": "video/mp4",
                "X-Upload-Content-Length": str(total),
            },
            content=json.dumps(metadata),
        )
        if init.status_code != 200:
            raise RuntimeError(f"YouTube upload init failed ({init.status_code}): {init.text[:400]}")
        session_url = init.headers.get("Location")
        if not session_url:
            raise RuntimeError("YouTube upload init did not return a session URL")

        sent = 0
        last: dict = {}
        with open(file_path, "rb") as fh:
            while True:
                chunk = fh.read(_CHUNK)
                if not chunk:
                    break
                start = sent
                end = sent + len(chunk) - 1
                r = await client.put(
                    session_url,
                    content=chunk,
                    headers={
                        "Content-Length": str(len(chunk)),
                        "Content-Range": f"bytes {start}-{end}/{total}",
                    },
                )
                sent = end + 1
                if on_progress:
                    try:
                        on_progress(sent, total)
                    except Exception:
                        pass
                if r.status_code in (200, 201):
                    last = r.json() or {}
                    break
                if r.status_code == 308:
                    continue
                raise RuntimeError(f"YouTube upload chunk failed ({r.status_code}): {r.text[:300]}")
        return last
