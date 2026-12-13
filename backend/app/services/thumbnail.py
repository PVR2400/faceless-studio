"""Thumbnail composition: base image + bold title overlay via FFmpeg drawtext."""
from __future__ import annotations

import asyncio
import subprocess
import tempfile
from pathlib import Path

from ..config import settings
from ..render.assemble import _WATERMARK_FONT_CANDIDATES, _escape_drawtext
from .fal_ai import generate_image as fal_generate_image
from .gemini import generate_image as gemini_generate_image
from .openai_images import generate_image as openai_generate_image
from .pollinations import generate_image as pollinations_generate_image

_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSansTelugu-Bold.ttf",
    *_WATERMARK_FONT_CANDIDATES,
]


async def generate_base_image(prompt: str) -> bytes:
    """Generate a thumbnail base image via the configured IMAGE_PROVIDER."""
    provider = (settings.IMAGE_PROVIDER or "fal").strip().lower()
    if provider == "gemini":
        data, _ = await gemini_generate_image(prompt)
    elif provider == "pollinations":
        data, _ = await pollinations_generate_image(prompt)
    elif provider == "openai":
        data, _ = await openai_generate_image(prompt)
    else:
        data, _ = await fal_generate_image(prompt)
    return data


def wrap_title(title: str, per_line: int = 16, max_lines: int = 3) -> list[str]:
    words = (title or "").strip().split()
    if not words:
        return []
    lines: list[str] = []
    cur = ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if cur and len(trial) > per_line:
            lines.append(cur)
            cur = w
        else:
            cur = trial
        if len(lines) >= max_lines:
            break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if len(lines) == max_lines and cur:
        lines[-1] = lines[-1].rstrip("…") + "…"
    return lines[:max_lines]


def _fontfile_arg() -> str:
    for cand in _FONT_CANDIDATES:
        if Path(cand).exists():
            return f"fontfile={cand}:"
    return ""


def _compose_sync(base_bytes: bytes, title: str) -> bytes:
    lines = wrap_title(title)
    if not lines:
        raise ValueError("title is empty")
    font = _fontfile_arg()
    font_size = 78 if len(lines) <= 2 else 64
    block_h = len(lines) * (font_size + 24)
    start_y = max(40, int(720 * 0.58 - block_h / 2))
    filters = ["scale=1280:720:force_original_aspect_ratio=increase", "crop=1280:720"]
    for i, line in enumerate(lines):
        y = start_y + i * (font_size + 24)
        filters.append(
            f"drawtext={font}text='{_escape_drawtext(line)}':fontsize={font_size}:"
            f"fontcolor=yellow:borderw=3:bordercolor=black@0.7:"
            f"shadowcolor=black@0.7:shadowx=3:shadowy=3:"
            f"x=(w-text_w)/2:y={y}"
        )
    filters.append("format=yuv420p")
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "base.img"
        dst = Path(td) / "thumb.jpg"
        src.write_bytes(base_bytes)
        r = subprocess.run(
            ["ffmpeg", "-y", "-i", str(src), "-vf", ",".join(filters),
             "-frames:v", "1", "-q:v", "3", str(dst)],
            capture_output=True, text=True, timeout=180,
        )
        if r.returncode != 0:
            raise RuntimeError(f"Thumbnail composition failed: {r.stderr[-600:]}")
        return dst.read_bytes()


async def compose_thumbnail(base_bytes: bytes, title: str) -> bytes:
    """Overlay a bold wrapped title on a base image; returns JPEG bytes (1280x720)."""
    return await asyncio.to_thread(_compose_sync, base_bytes, title)
