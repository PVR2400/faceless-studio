"""Pollinations.ai free image generation (Phase 1 milestone 5.5).

GET https://image.pollinations.ai/prompt/{prompt}?width=1280&height=720&model=flux&nologo=true
Returns raw image bytes. No API key, no signup.
Free anonymous tier: 1 image per 45 seconds per IP (HTTP 402 FREE_LIMIT with
a "Retry after Ns" hint) — handled via request pacing + parsed backoff.
Docs: https://pollinations.ai
"""
from __future__ import annotations

import asyncio
import re
import time
from urllib.parse import quote

import httpx

MAX_RETRIES = 5
_MIN_INTERVAL = 46.0  # seconds between image requests (free tier: 1 / 45s)

_last_request_at = 0.0
_pace_lock = asyncio.Lock()


async def _respect_pace() -> None:
    """Ensure >= _MIN_INTERVAL since the previous image request (per process)."""
    global _last_request_at
    async with _pace_lock:
        now = time.monotonic()
        wait = _MIN_INTERVAL - (now - _last_request_at)
        if _last_request_at and wait > 0:
            await asyncio.sleep(wait)
        _last_request_at = time.monotonic()


def _retry_delay(resp: httpx.Response, attempt: int) -> float:
    header = resp.headers.get("Retry-After")
    if header:
        try:
            return min(float(header), 120.0)
        except ValueError:
            pass
    m = re.search(rb"Retry after (\d+)s", resp.content or b"")
    if m:
        return min(float(m.group(1)) + 2.0, 120.0)
    return float(min(15 * (2**attempt), 90))


def _ext_from_content(data: bytes, content_type: str) -> str:
    ct = (content_type or "").lower()
    if "png" in ct or data[:4] == b"\x89PNG":
        return ".png"
    if "webp" in ct or data[:4] == b"RIFF":
        return ".webp"
    return ".jpg"


async def generate_image(
    prompt: str, api_key: str = "", *, _transport: httpx.AsyncBaseTransport | None = None,
    seed: int | None = None, width: int = 1920, height: int = 1080, enhance: bool = True,
) -> tuple[bytes, str]:
    """Generate one image via Pollinations (landscape by default); returns (bytes, ext).
    A fixed seed keeps a character's portraits alike across moods."""
    await _respect_pace()
    url = f"https://image.pollinations.ai/prompt/{quote(prompt)}"
    params = {"width": width, "height": height, "model": "flux", "nologo": "true",
              "enhance": "true" if enhance else "false"}
    if seed is not None:
        params["seed"] = int(seed)
    async with httpx.AsyncClient(timeout=300, transport=_transport, follow_redirects=True) as client:
        for attempt in range(MAX_RETRIES + 1):
            resp = await client.get(url, params=params)
            if resp.status_code == 200 and resp.content:
                ctype = resp.headers.get("content-type", "")
                if "image" in ctype or resp.content[:4] in (b"\x89PNG", b"\xff\xd8\xff\x00", b"RIFF"):
                    return resp.content, _ext_from_content(resp.content, ctype)
                raise RuntimeError(f"Pollinations returned non-image: {resp.content[:120]!r}")
            if resp.status_code in (402, 429, 500, 502, 503) and attempt < MAX_RETRIES:
                await asyncio.sleep(_retry_delay(resp, attempt))
                continue
            raise RuntimeError(
                f"Pollinations image failed ({resp.status_code}): {resp.content[:200]!r}"
            )
    raise RuntimeError("Pollinations image failed after retries")
