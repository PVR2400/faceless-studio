"""Pollinations.ai free image generation (Phase 1 milestone 5.5).

GET https://image.pollinations.ai/prompt/{prompt}?width=1280&height=720&model=flux&nologo=true
Returns raw image bytes. No API key, no signup. Anonymous tier is
rate-limited, so 429/5xx are retried with backoff.
Docs: https://pollinations.ai
"""
from __future__ import annotations

import asyncio
from urllib.parse import quote

import httpx

MAX_RETRIES = 3


def _ext_from_content(data: bytes, content_type: str) -> str:
    ct = (content_type or "").lower()
    if "png" in ct or data[:4] == b"\x89PNG":
        return ".png"
    if "webp" in ct or data[:4] == b"RIFF":
        return ".webp"
    return ".jpg"


async def generate_image(
    prompt: str, api_key: str = "", *, _transport: httpx.AsyncBaseTransport | None = None
) -> tuple[bytes, str]:
    """Generate one landscape image via Pollinations; returns (bytes, ext)."""
    url = f"https://image.pollinations.ai/prompt/{quote(prompt)}"
    params = {"width": 1280, "height": 720, "model": "flux", "nologo": "true"}
    async with httpx.AsyncClient(timeout=300, transport=_transport, follow_redirects=True) as client:
        for attempt in range(MAX_RETRIES + 1):
            resp = await client.get(url, params=params)
            if resp.status_code == 200 and resp.content:
                ctype = resp.headers.get("content-type", "")
                if "image" in ctype or resp.content[:4] in (b"\x89PNG", b"\xff\xd8\xff\x00", b"RIFF"):
                    return resp.content, _ext_from_content(resp.content, ctype)
                raise RuntimeError(f"Pollinations returned non-image: {resp.content[:120]!r}")
            if resp.status_code in (429, 500, 502, 503) and attempt < MAX_RETRIES:
                wait = resp.headers.get("Retry-After")
                try:
                    delay = min(float(wait), 60.0) if wait else float(min(5 * (2**attempt), 40))
                except ValueError:
                    delay = float(min(5 * (2**attempt), 40))
                await asyncio.sleep(delay)
                continue
            raise RuntimeError(
                f"Pollinations image failed ({resp.status_code}): {resp.content[:200]!r}"
            )
    raise RuntimeError("Pollinations image failed after retries")
