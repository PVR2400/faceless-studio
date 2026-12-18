"""YouTube Data API v3: OAuth exchange/refresh, channel info, resumable upload.

One Google Cloud OAuth client serves all connected channels (each connection
is a separate Google sign-in). Cost: videos.insert = 1600 units/upload;
default project quota 10,000/day covers 5 channels x 1 video/day.
"""
from __future__ import annotations

import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

import httpx

from ..config import settings

AUTH_BASE = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
CAPTIONS_SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    CAPTIONS_SCOPE,  # captions.insert (connections made before this need a reconnect)
]


def has_captions_scope(scopes: str | None) -> bool:
    return CAPTIONS_SCOPE in (scopes or "").split()
_CHUNK = 8 * 1024 * 1024


STATE_TTL = 3600  # seconds the user has to finish Google's consent screen


def _state_sig(payload: str) -> str:
    import hashlib
    import hmac

    key = (settings.API_SECRET or settings.GOOGLE_CLIENT_SECRET or "").encode()
    return hmac.new(key, payload.encode(), hashlib.sha256).hexdigest()[:32]


def make_state(channel_id: int) -> str:
    """channel:expiry:nonce:signature — the OAuth callback is a public URL,
    so the state must prove the flow was started from this app."""
    payload = f"{channel_id}:{int(datetime.now(timezone.utc).timestamp()) + STATE_TTL}:{secrets.token_urlsafe(9)}"
    return f"{payload}:{_state_sig(payload)}"


def parse_state(state: str) -> int | None:
    """Channel id from a valid, unexpired, correctly signed state; else None."""
    import hmac

    try:
        payload, sig = str(state).rsplit(":", 1)
        channel, exp, _nonce = payload.split(":", 2)
        if not hmac.compare_digest(sig, _state_sig(payload)):
            return None
        if int(exp) < datetime.now(timezone.utc).timestamp():
            return None
        return int(channel)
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


def sanitize_tags(tags: list[str] | None) -> list[str]:
    """YouTube rejects tags whose total length (incl. separators) exceeds
    500 chars with invalidTags (400). Clean whitespace/commas, cap each tag
    at 100 chars and the running total at 490."""
    out: list[str] = []
    total = 0
    for raw in tags or []:
        t = re.sub(r"\s+", " ", str(raw).replace(",", " ")).strip()[:100]
        if not t:
            continue
        add = len(t) + 2
        if total + add > 490:
            continue
        out.append(t)
        total += add
        if len(out) >= 50:
            break
    return out


SCHEDULE_MIN_LEAD = timedelta(minutes=15)
SCHEDULE_MAX_AHEAD = timedelta(days=365)


def parse_publish_at(value, *, now: datetime | None = None) -> datetime | None:
    """Parse a scheduled publish time (ISO 8601). Empty -> None.
    Naive values are treated as UTC. Raises ValueError when invalid, less
    than 15 minutes ahead (the upload itself needs time), or > 1 year out."""
    if value is None or str(value).strip() == "":
        return None
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("publish_at must be an ISO 8601 date-time")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(timezone.utc)
    now = now or datetime.now(timezone.utc)
    if dt < now + SCHEDULE_MIN_LEAD:
        raise ValueError("Scheduled time must be at least 15 minutes from now")
    if dt > now + SCHEDULE_MAX_AHEAD:
        raise ValueError("Scheduled time must be within one year")
    return dt


def _rfc3339(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


async def upload_video(
    file_path: Path,
    access_token: str,
    *,
    title: str,
    description: str = "",
    tags: list[str] | None = None,
    privacy: str = "private",
    category_id: str = "24",
    made_for_kids: bool = False,
    language: str = "",
    publish_at: datetime | None = None,
    contains_synthetic_media: bool = True,
    on_progress=None,
    _transport=None,
) -> dict:
    """Resumable upload. Returns the created video resource (id, snippet...).

    publish_at schedules the video: YouTube requires privacyStatus=private,
    then flips it to public at that time on its own (no scheduler on our side)."""
    total = file_path.stat().st_size
    snippet = {
        "title": (title or "Untitled").strip()[:100],
        "description": (description or "")[:5000],
        "tags": sanitize_tags(tags),
        "categoryId": category_id,
    }
    if language:
        snippet["defaultLanguage"] = language
        snippet["defaultAudioLanguage"] = language
    # containsSyntheticMedia = YouTube's "altered or synthetic content"
    # disclosure (Studio's "Altered content: Yes"). AI voice + AI visuals ->
    # default True.
    status = {
        "privacyStatus": privacy,
        "madeForKids": bool(made_for_kids),
        "containsSyntheticMedia": bool(contains_synthetic_media),
    }
    if publish_at is not None:
        status["privacyStatus"] = "private"
        status["publishAt"] = _rfc3339(publish_at)
    metadata = {"snippet": snippet, "status": status}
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

        def _ack_end(resp: httpx.Response) -> int | None:
            m = re.search(r"bytes=0-(\d+)", resp.headers.get("Range", ""))
            return int(m.group(1)) if m else None

        def _report(sent_now: int) -> None:
            if on_progress:
                try:
                    on_progress(sent_now, total)
                except Exception:
                    pass

        sent = 0
        last: dict = {}
        guard = 0
        with open(file_path, "rb") as fh:
            while True:
                guard += 1
                if guard > 2000:
                    raise RuntimeError("YouTube upload did not converge (too many resume rounds)")
                if sent >= total:
                    # Finalize handshake: empty PUT with */total tells Google
                    # to complete (200/201) or report where it actually stopped (308).
                    r = await client.put(
                        session_url,
                        content=b"",
                        headers={
                            "Content-Length": "0",
                            "Content-Range": f"bytes */{total}",
                        },
                    )
                    if r.status_code in (200, 201):
                        last = r.json() or {}
                        break
                    if r.status_code == 308:
                        ack = _ack_end(r)
                        if ack is not None and ack < sent:
                            sent = ack + 1
                            continue
                    raise RuntimeError(f"YouTube upload finalize failed ({r.status_code}): {r.text[:300]}")
                fh.seek(sent)
                chunk = fh.read(_CHUNK)
                if not chunk:
                    continue  # sent==total handled above; defensive
                start = sent
                end = sent + len(chunk) - 1
                r = None
                last_exc: Exception | None = None
                for _attempt in range(3):
                    try:
                        r = await client.put(
                            session_url,
                            content=chunk,
                            headers={
                                "Content-Length": str(len(chunk)),
                                "Content-Range": f"bytes {start}-{end}/{total}",
                            },
                        )
                        break
                    except (httpx.TimeoutException, httpx.TransportError) as e:
                        last_exc = e
                        r = None
                if r is None:
                    raise RuntimeError(f"YouTube upload chunk failed after retries: {last_exc}")
                if r.status_code in (200, 201):
                    sent = end + 1
                    _report(sent)
                    last = r.json() or {}
                    break
                if r.status_code == 308:
                    ack = _ack_end(r)
                    # Resume from Google's acknowledged offset, not our assumption.
                    sent = ack + 1 if ack is not None else end + 1
                    _report(sent)
                    continue
                raise RuntimeError(f"YouTube upload chunk failed ({r.status_code}): {r.text[:300]}")
        return last


def _parse_yt_time(value: str | None):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        return None


async def find_recent_upload(
    access_token: str,
    expected_title: str,
    *,
    since: datetime | None = None,
    _transport=None,
) -> dict | None:
    """Find a just-uploaded video on the authorized channel (reconciliation
    for uploads whose final response was lost). Returns {id,title,published_at}
    or None. Exact-title matches win; otherwise a single upload inside the
    time window is accepted (custom titles from the publish panel aren't
    stored on our side)."""
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient(timeout=60, transport=_transport) as client:
        ch = await client.get(
            "https://youtube.googleapis.com/youtube/v3/channels",
            params={"part": "contentDetails", "mine": "true"},
            headers=headers,
        )
        if ch.status_code != 200:
            raise RuntimeError(f"channels.list failed ({ch.status_code}): {ch.text[:300]}")
        items = (ch.json() or {}).get("items") or []
        if not items:
            return None
        uploads_id = (((items[0].get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads"))
        if not uploads_id:
            return None
        pl = await client.get(
            "https://youtube.googleapis.com/youtube/v3/playlistItems",
            params={"part": "snippet,contentDetails", "playlistId": uploads_id, "maxResults": 10},
            headers=headers,
        )
        if pl.status_code != 200:
            raise RuntimeError(f"playlistItems.list failed ({pl.status_code}): {pl.text[:300]}")
    candidates = []
    for it in (pl.json() or {}).get("items") or []:
        cd = it.get("contentDetails") or {}
        sn = it.get("snippet") or {}
        vid = cd.get("videoId") or (sn.get("resourceId") or {}).get("videoId")
        if not vid:
            continue
        published = _parse_yt_time(cd.get("videoPublishedAt"))
        candidates.append(
            {"id": vid, "title": sn.get("title") or "", "published_at": published}
        )
    if not candidates:
        return None
    expected = (expected_title or "").strip()[:100]
    exact = [c for c in candidates if expected and c["title"].strip() == expected]
    if exact:
        return exact[0]
    if since is not None:
        in_window = [
            c for c in candidates
            if c["published_at"] is not None and c["published_at"] >= since
        ]
        if len(in_window) == 1:
            return in_window[0]
    return None


async def upload_caption(
    video_id: str,
    access_token: str,
    srt: bytes,
    *,
    language: str,
    name: str = "",
    _transport=None,
) -> dict:
    """captions.insert (multipart: JSON snippet + SRT). 400 quota units.
    Needs the youtube.force-ssl scope; raises RuntimeError on failure
    (caller treats it as non-fatal)."""
    boundary = "fs" + secrets.token_hex(12)
    meta = json.dumps(
        {"snippet": {"videoId": video_id, "language": language or "en", "name": name, "isDraft": False}}
    ).encode()
    body = (
        f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode()
        + meta
        + f"\r\n--{boundary}\r\nContent-Type: application/octet-stream\r\n\r\n".encode()
        + srt
        + f"\r\n--{boundary}--\r\n".encode()
    )
    async with httpx.AsyncClient(timeout=120, transport=_transport) as client:
        resp = await client.post(
            "https://www.googleapis.com/upload/youtube/v3/captions",
            params={"part": "snippet", "uploadType": "multipart"},
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": f"multipart/related; boundary={boundary}",
            },
            content=body,
        )
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"captions.insert failed ({resp.status_code}): {resp.text[:300]}")
        return resp.json() or {}


async def set_thumbnail(video_id: str, access_token: str, image_path: Path, _transport=None) -> dict:
    """Upload a custom thumbnail (thumbnails.set). Requires a phone-verified
    channel for custom thumbnails; raises RuntimeError otherwise (caller
    treats it as non-fatal)."""
    data = Path(image_path).read_bytes()
    async with httpx.AsyncClient(timeout=120, transport=_transport) as client:
        resp = await client.post(
            "https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
            params={"videoId": video_id},
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "image/jpeg",
            },
            content=data,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"thumbnails.set failed ({resp.status_code}): {resp.text[:300]}")
        return resp.json() or {}
