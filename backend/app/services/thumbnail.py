"""Thumbnail composition: base image + bold title overlay.

The title is drawn with ffmpeg's `ass` filter and shaping=complex (libass +
HarfBuzz). The plain drawtext filter in Debian's ffmpeg has no complex-script
shaping, so Telugu/Indic vowel signs and conjuncts came out broken.
"""
from __future__ import annotations

import asyncio
import subprocess
import tempfile
from pathlib import Path

from .image_gen import generate_image_any
from .subtitles import _ass_text

W, H = 1280, 720


async def generate_base_image(prompt: str) -> bytes:
    """Generate a thumbnail base image via the configured IMAGE_PROVIDER."""
    data, _ = await generate_image_any(prompt)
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
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:  # only mark truncation when words were dropped
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip("…") + "…"
    return lines


def font_for_text(text: str) -> str:
    """Installed Noto family matching the title's script (fonts-noto-core)."""
    for ch in text:
        cp = ord(ch)
        if 0x0C00 <= cp <= 0x0C7F:
            return "Noto Sans Telugu"
        if 0x0900 <= cp <= 0x097F:
            return "Noto Sans Devanagari"
        if 0x0B80 <= cp <= 0x0BFF:
            return "Noto Sans Tamil"
    return "Noto Sans"


def build_title_ass(lines: list[str], font: str) -> str:
    # libass sizes by line height (incl. the tall Indic ascent/descent), so these
    # are larger than the old drawtext em-sizes to keep the same visual weight.
    size = 108 if len(lines) <= 2 else 92
    # Colours are &HAABBGGRR: yellow text, ~70% opaque black outline + shadow.
    style = (
        f"Style: Title,{font},{size},&H0000FFFF,&H0000FFFF,&H4D000000,&H4D000000,"
        "-1,0,0,0,100,100,0,0,1,4,4,5,40,40,40,1"
    )
    text = _ass_text("\n".join(lines))
    return "\n".join([
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {W}",
        f"PlayResY: {H}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        style,
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        f"Dialogue: 0,0:00:00.00,0:00:10.00,Title,,0,0,0,,{{\\pos({W // 2},{int(H * 0.58)})}}{text}",
        "",
    ])


def _compose_sync(base_bytes: bytes, title: str) -> bytes:
    lines = wrap_title(title)
    if not lines:
        raise ValueError("title is empty")
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "base.img"
        dst = Path(td) / "thumb.jpg"
        ass = Path(td) / "title.ass"
        src.write_bytes(base_bytes)
        ass.write_text(build_title_ass(lines, font_for_text(title)), encoding="utf-8")
        ass_path = ass.as_posix().replace(":", "\\:")
        vf = (
            f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
            f"ass='{ass_path}':shaping=complex,format=yuv420p"
        )
        r = subprocess.run(
            ["ffmpeg", "-y", "-i", str(src), "-vf", vf,
             "-frames:v", "1", "-q:v", "3", str(dst)],
            capture_output=True, text=True, timeout=180,
        )
        if r.returncode != 0:
            raise RuntimeError(f"Thumbnail composition failed: {r.stderr[-600:]}")
        return dst.read_bytes()


async def compose_thumbnail(base_bytes: bytes, title: str) -> bytes:
    """Overlay a bold wrapped title on a base image; returns JPEG bytes (1280x720)."""
    return await asyncio.to_thread(_compose_sync, base_bytes, title)
