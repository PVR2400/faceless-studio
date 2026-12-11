"""Pexels stock-photo client (Phase 1 milestone 5.5).

Free API (https://www.pexels.com/api/): search by keywords, download the
best landscape photo, store it as the scene visual. No attribution required
(photographer credit appreciated but optional).
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

import httpx

from ..config import settings

SEARCH_URL = "https://api.pexels.com/v1/search"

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


async def fetch_photo_bytes(
    query: str, api_key: str = "", *, _transport: httpx.AsyncBaseTransport | None = None
) -> tuple[bytes, str] | None:
    """Search Pexels for `query`; return (image_bytes, ext) of the top hit.

    Returns None when there are no results. Raises RuntimeError on API errors.
    """
    key = api_key or settings.PEXELS_API_KEY
    if not key:
        raise RuntimeError("PEXELS_API_KEY is not set")

    async with httpx.AsyncClient(timeout=60, transport=_transport) as client:
        resp = await client.get(
            SEARCH_URL,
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
        if not url:
            return None

        img = await client.get(url)
        if img.status_code != 200:
            raise RuntimeError(f"Pexels download failed ({img.status_code})")
        ext = Path(urlparse(url).path).suffix.lower()
        if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
            ext = ".jpg"
        return img.content, ext
