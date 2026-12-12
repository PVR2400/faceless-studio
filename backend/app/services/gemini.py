"""Google Gemini image generation client (Phase 1 milestone 5.5).

REST: POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key=<API_KEY>
Body: {"contents": [{"parts": [{"text": prompt}]}],
       "generationConfig": {"responseModalities": ["IMAGE"],
                            "imageConfig": {"aspectRatio": "16:9"}}}
Resp: candidates[].content.parts[].inlineData {mimeType, data(base64)}

Free AI Studio keys work within daily quota:
get one at https://aistudio.google.com/apikey
"""
from __future__ import annotations

import asyncio
import base64

import httpx

from ..config import settings

MAX_RETRIES = 3  # backoff retries on 429/503 (free-tier per-minute limits)


def _retry_wait(resp: httpx.Response, attempt: int) -> float:
    retry_after = resp.headers.get("Retry-After")
    if retry_after:
        try:
            return min(float(retry_after), 120.0)
        except ValueError:
            pass
    return float(min(10 * (2**attempt), 60))


async def generate_image(
    prompt: str, api_key: str = "", *, _transport: httpx.AsyncBaseTransport | None = None
) -> tuple[bytes, str]:
    """Generate one 16:9 image; returns (bytes, ext)."""
    key = api_key or settings.GEMINI_API_KEY
    if not key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set (free key: https://aistudio.google.com/apikey)"
        )
    model = settings.GEMINI_IMAGE_MODEL or "gemini-2.5-flash-image"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {"aspectRatio": "16:9"},
        },
    }
    async with httpx.AsyncClient(timeout=180, transport=_transport) as client:
        data = None
        for attempt in range(MAX_RETRIES + 1):
            resp = await client.post(url, params={"key": key}, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                break
            if resp.status_code in (429, 503) and attempt < MAX_RETRIES:
                await asyncio.sleep(_retry_wait(resp, attempt))
                continue
            hint = (
                " Free-tier quota exhausted — check https://ai.dev/rate-limit"
                if resp.status_code == 429
                else ""
            )
            raise RuntimeError(
                f"Gemini image failed ({resp.status_code}): {resp.text[:200]}{hint}"
            )

    for cand in data.get("candidates", []):
        for part in (cand.get("content") or {}).get("parts", []):
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                mime = (inline.get("mimeType") or inline.get("mime_type") or "image/png").lower()
                ext = ".png" if "png" in mime else ".jpg"
                return base64.b64decode(inline["data"]), ext
    raise RuntimeError(f"Gemini returned no image: {str(data)[:200]}")
