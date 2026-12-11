"""Stock-photo client (Phase 1 milestone 5.5) — provider-swappable.

Providers (settings.STOCK_PROVIDER):
- "pixabay" (default): https://pixabay.com/api/ — free key, no card.
- "pexels": https://api.pexels.com/v1/search — free key (issuance paused).
- "openverse": https://api.openverse.org/v1/images/ — no key, CC0 images.

All return (image_bytes, ext) of the top landscape hit, or None if no hits.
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


async def _download(client: httpx.AsyncClient, url: str) -> tuple[bytes, str]:
    resp = await client.get(url)
    if resp.status_code != 200:
        raise RuntimeError(f"Stock download failed ({resp.status_code})")
    ext = Path(urlparse(url).path).suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        ext = ".jpg"
    return resp.content, ext


async def _pexels(query: str, key: str, client: httpx.AsyncClient):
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
    url = src.get("large2x") or src.get("large") or src.get("original")
    return await _download(client, url) if url else None


async def _pixabay(query: str, key: str, client: httpx.AsyncClient):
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
    url = hits[0].get("largeImageURL") or hits[0].get("webformatURL")
    return await _download(client, url) if url else None


async def _openverse(query: str, client: httpx.AsyncClient):
    resp = await client.get(
        "https://api.openverse.org/v1/images/",
        params={"q": query, "license": "cc0", "page_size": 5},
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Openverse search failed ({resp.status_code}): {resp.text[:200]}")
    results = resp.json().get("results") or []
    if not results:
        return None
    url = results[0].get("url")
    return await _download(client, url) if url else None


async def fetch_photo_bytes(
    query: str, api_key: str = "", *, _transport: httpx.AsyncBaseTransport | None = None
) -> tuple[bytes, str] | None:
    """Search the configured stock provider; return (bytes, ext) of top hit."""
    provider = (settings.STOCK_PROVIDER or "pixabay").strip().lower()
    async with httpx.AsyncClient(timeout=60, transport=_transport) as client:
        if provider == "openverse":
            return await _openverse(query, client)
        if provider == "pexels":
            key = api_key or settings.PEXELS_API_KEY
            if not key:
                raise RuntimeError("PEXELS_API_KEY is not set")
            return await _pexels(query, key, client)
        key = api_key or settings.PIXABAY_API_KEY
        if not key:
            raise RuntimeError(
                "PIXABAY_API_KEY is not set (free key: https://pixabay.com/api/docs)"
            )
        return await _pixabay(query, key, client)
