"""Stock-photo client (Phase 1 milestone 5.5) — provider-swappable.

Providers (settings.STOCK_PROVIDER):
- "pixabay" (default): https://pixabay.com/api/ — free key, no card.
- "pexels": https://api.pexels.com/v1/search — free key (issuance paused).
- "openverse": https://api.openverse.org/v1/images/ — no key, CC0 images.

Searches degrade gracefully: if a long, specific query returns nothing,
progressively shorter variants (4 → 3 → 2 words) are tried before giving up.
All providers return (image_bytes, ext) of the top landscape hit, or None.
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

import httpx

from ..config import settings

_STOPWORDS = set(
    "a an the of at on in with and or to for from behind under over into during "
    "while cinematic photorealistic shot view scene image photo picture footage "
    "dramatic beautiful stunning closeup wide angle low".split()
)


def derive_query(prompt: str) -> str:
    """Turn a long visual prompt into a short stock-search phrase."""
    words = re.findall(r"[a-zA-Z][a-zA-Z\-']+", (prompt or "").lower())
    kept = [w for w in words if w not in _STOPWORDS]
    query = " ".join(kept[:6])
    return query or (prompt or "")[:60].strip()


def query_variants(query: str) -> list[str]:
    """Full query first, then progressively shorter prefixes."""
    words = (query or "").split()
    out: list[str] = []
    for n in (len(words), 4, 3, 2):
        if 0 < n <= len(words):
            v = " ".join(words[:n])
            if v and v not in out:
                out.append(v)
    return out or [query]


async def _download(client: httpx.AsyncClient, url: str) -> tuple[bytes, str]:
    resp = await client.get(url)
    if resp.status_code != 200:
        raise RuntimeError(f"Stock download failed ({resp.status_code})")
    ext = Path(urlparse(url).path).suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        ext = ".jpg"
    return resp.content, ext


async def _pexels_url(query: str, key: str, client: httpx.AsyncClient) -> str | None:
    resp = await client.get(
        "https://api.pexels.com/v1/search",
        params={"query": query, "per_page": 5, "orientation": "landscape"},
        headers={"Authorization": key},
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Pexels search failed ({resp.status_code}): {resp.text[:200]}")
    photos = resp.json().get("photos") or []
    if not photos:
        return None
    src = photos[0].get("src") or {}
    return src.get("large2x") or src.get("large") or src.get("original")


async def _pixabay_url(query: str, key: str, client: httpx.AsyncClient) -> str | None:
    resp = await client.get(
        "https://pixabay.com/api/",
        params={
            "key": key,
            "q": query,
            "image_type": "photo",
            "orientation": "horizontal",
            "per_page": 5,
            "safesearch": "true",
        },
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Pixabay search failed ({resp.status_code}): {resp.text[:200]}")
    hits = resp.json().get("hits") or []
    if not hits:
        return None
    return hits[0].get("largeImageURL") or hits[0].get("webformatURL")


async def _openverse_url(query: str, client: httpx.AsyncClient) -> str | None:
    resp = await client.get(
        "https://api.openverse.org/v1/images/",
        params={"q": query, "license": "cc0", "page_size": 5},
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Openverse search failed ({resp.status_code}): {resp.text[:200]}")
    results = resp.json().get("results") or []
    if not results:
        return None
    return results[0].get("url")


async def fetch_music_bytes(
    query: str, *, _transport: httpx.AsyncBaseTransport | None = None
) -> tuple[bytes, str] | None:
    """Find a royalty-free music track via Openverse audio; return (bytes, ext).

    Openverse audio = CC0/public-domain tracks (Wikimedia, Free Music Archive).
    Returns None when nothing matches.
    """
    async with httpx.AsyncClient(timeout=120, transport=_transport, follow_redirects=True) as client:
        resp = await client.get(
            "https://api.openverse.org/v1/audio/",
            params={"q": query, "license": "cc0", "page_size": 5},
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Music search failed ({resp.status_code}): {resp.text[:200]}")
        results = resp.json().get("results") or []
        for item in results:
            url = item.get("url")
            if not url:
                continue
            got = await client.get(url)
            if got.status_code != 200 or not got.content:
                continue
            ext = Path(urlparse(url).path).suffix.lower()
            if ext not in {".mp3", ".wav", ".ogg", ".m4a", ".flac"}:
                ext = ".mp3"
            return got.content, ext
    return None


AUDIO_SUFFIXES = (".openverse.org", ".wikimedia.org", ".freesound.org", "pixabay.com", "archive.org")


async def search_music(
    query: str, limit: int = 12, *, _transport: httpx.AsyncBaseTransport | None = None
) -> list[dict]:
    """Search Openverse audio (CC0) tracks; returns [{title, creator, duration, url, license}]."""
    async with httpx.AsyncClient(timeout=60, follow_redirects=True, transport=_transport) as client:
        resp = await client.get(
            "https://api.openverse.org/v1/audio/",
            params={"q": query or "documentary background music", "license": "cc0", "page_size": limit},
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Music search failed ({resp.status_code}): {resp.text[:200]}")
        results = resp.json().get("results") or []
    tracks = []
    for item in results:
        if not item.get("url"):
            continue
        tracks.append(
            {
                "title": item.get("title") or "Untitled",
                "creator": item.get("creator") or "",
                "duration": item.get("duration"),
                "url": item["url"],
                "license": item.get("license") or "cc0",
                "foreign_url": item.get("foreign_landing_url") or "",
            }
        )
    return tracks


async def fetch_music_bytes_by_url(
    url: str, *, _transport: httpx.AsyncBaseTransport | None = None
) -> tuple[bytes, str] | None:
    """Download a specific track URL (host-allowlisted) for storage."""
    from urllib.parse import urlparse

    parsed = urlparse(url or "")
    host = (parsed.hostname or "").lower()
    host_ok = any(host == s.lstrip(".") or host.endswith(s) for s in AUDIO_SUFFIXES)
    if parsed.scheme != "https" or not host_ok:
        raise ValueError("Only HTTPS downloads from trusted free-music hosts are allowed")
    async with httpx.AsyncClient(timeout=180, transport=_transport, follow_redirects=True) as client:
        resp = await client.get(url)
        if resp.status_code != 200 or not resp.content:
            raise RuntimeError(f"Music download failed ({resp.status_code})")
        if len(resp.content) > 40 * 1024 * 1024:
            raise RuntimeError("Music file too large (max 40 MB)")
        ext = Path(parsed.path).suffix.lower()
        if ext not in {".mp3", ".wav", ".ogg", ".m4a", ".flac"}:
            ext = ".mp3"
        return resp.content, ext


async def fetch_photo_bytes(
    query: str, api_key: str = "", *, _transport: httpx.AsyncBaseTransport | None = None
) -> tuple[bytes, str] | None:
    """Search the configured stock provider, degrading the query as needed."""
    provider = (settings.STOCK_PROVIDER or "pixabay").strip().lower()

    if provider == "openverse":
        async def search(q: str, client: httpx.AsyncClient) -> str | None:
            return await _openverse_url(q, client)
    elif provider == "pexels":
        key = api_key or settings.PEXELS_API_KEY
        if not key:
            raise RuntimeError("PEXELS_API_KEY is not set")

        async def search(q: str, client: httpx.AsyncClient) -> str | None:
            return await _pexels_url(q, key, client)
    else:
        key = api_key or settings.PIXABAY_API_KEY
        if not key:
            raise RuntimeError(
                "PIXABAY_API_KEY is not set (free key: https://pixabay.com/api/docs)"
            )

        async def search(q: str, client: httpx.AsyncClient) -> str | None:
            return await _pixabay_url(q, key, client)

    async with httpx.AsyncClient(timeout=60, transport=_transport) as client:
        for variant in query_variants(query):
            url = await search(variant, client)
            if url:
                return await _download(client, url)
    return None
