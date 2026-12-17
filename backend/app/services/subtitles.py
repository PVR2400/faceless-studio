"""Script-aligned subtitles (SRT) from scene narration + voice durations.

We already know every word that is spoken (the scene narration Sarvam read)
and how long each scene's voice lasts, so captions come straight from the
script: exact Telugu/English text, no speech-to-text errors or cost.

Timeline matches assemble.py: scenes are hard-cut back to back and each
lasts its voice duration + TAIL. Inside a scene, cue time is shared out in
proportion to text length (a good proxy for speaking time at a fixed pace).
"""
from __future__ import annotations

import re

TAIL = 0.35          # keep in sync with app.render.assemble.TAIL
LINE_CHARS = 42      # broadcast-style line length
MAX_LINES = 2
CUE_CHARS = LINE_CHARS * MAX_LINES
MIN_CUE_SECONDS = 0.7

_SENTENCE_END = re.compile(r"(?<=[.!?।॥])\s+")
_CLAUSE_END = re.compile(r"(?<=[,;:—])\s+")


def _weight(text: str) -> int:
    return max(1, len(re.sub(r"\s+", "", text)))


def _split_words(text: str, limit: int) -> list[str]:
    out, cur = [], ""
    for w in text.split():
        cand = f"{cur} {w}".strip()
        if cur and len(cand) > limit:
            out.append(cur)
            cur = w
        else:
            cur = cand
    if cur:
        out.append(cur)
    return out


def split_cues(narration: str, limit: int = CUE_CHARS) -> list[str]:
    """Sentence-first chunking; long sentences break at clauses, then words."""
    text = re.sub(r"\s+", " ", narration or "").strip()
    if not text:
        return []
    cues: list[str] = []
    for sentence in _SENTENCE_END.split(text):
        if len(sentence) <= limit:
            cues.append(sentence)
            continue
        buf = ""
        for clause in _CLAUSE_END.split(sentence):
            cand = f"{buf} {clause}".strip()
            if len(cand) <= limit:
                buf = cand
                continue
            if buf:
                cues.append(buf)
            if len(clause) <= limit:
                buf = clause
            else:
                parts = _split_words(clause, limit)
                cues.extend(parts[:-1])
                buf = parts[-1] if parts else ""
        if buf:
            cues.append(buf)
    return [c for c in cues if c.strip()]


def wrap_lines(cue: str, width: int = LINE_CHARS) -> str:
    """Two balanced lines max (split near the middle on a space)."""
    if len(cue) <= width:
        return cue
    mid = len(cue) // 2
    left = cue.rfind(" ", 0, mid + 1)
    right = cue.find(" ", mid)
    cands = [i for i in (left, right) if i > 0]
    if not cands:
        return cue
    cut = min(cands, key=lambda i: abs(i - mid))
    return cue[:cut].strip() + "\n" + cue[cut:].strip()


def _ts(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_cues(scenes: list[tuple[str, float]], tail: float = TAIL) -> list[tuple[float, float, str]]:
    """scenes: [(narration, voice_seconds)] in order -> [(start, end, text)]."""
    cues: list[tuple[float, float, str]] = []
    offset = 0.0
    for narration, voice in scenes:
        voice = max(0.0, float(voice or 0.0))
        parts = split_cues(narration)
        if parts and voice > 0:
            total = sum(_weight(p) for p in parts)
            t = offset
            for i, p in enumerate(parts):
                share = voice * _weight(p) / total
                end = offset + voice if i == len(parts) - 1 else t + share
                cues.append((t, max(end, t + MIN_CUE_SECONDS), wrap_lines(p)))
                t = end
        offset += voice + tail
    # MIN_CUE_SECONDS may push an end past the next start: clip overlaps.
    for i in range(len(cues) - 1):
        s, e, txt = cues[i]
        nxt = cues[i + 1][0]
        if e > nxt:
            cues[i] = (s, nxt, txt)
    return cues


def build_srt(scenes: list[tuple[str, float]], tail: float = TAIL) -> str:
    blocks = [
        f"{i}\n{_ts(s)} --> {_ts(e)}\n{txt}\n"
        for i, (s, e, txt) in enumerate(build_cues(scenes, tail), start=1)
    ]
    return "\n".join(blocks)


def _ass_ts(seconds: float) -> str:
    cs = int(round(max(0.0, seconds) * 100))
    h, cs = divmod(cs, 360_000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def _ass_text(text: str) -> str:
    # Braces start ASS override blocks and backslashes start codes.
    safe = text.replace("\\", "/").replace("{", "(").replace("}", ")")
    return safe.replace("\n", "\\N")


def build_ass(scenes: list[tuple[str, float]], font: str, tail: float = TAIL) -> str:
    """Same cues as build_srt, as an ASS file for burning in at 1080p.

    Burned via ffmpeg's `ass` filter with shaping=complex: Indic scripts need
    complex (HarfBuzz) shaping, otherwise Telugu conjuncts (e.g. స్ర, స్థ)
    render as separate letters with a visible virama."""
    cues = build_cues(scenes, tail)
    if not cues:
        return ""
    head = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1920\n"
        "PlayResY: 1080\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        # white text, 5px black outline, bottom-centre, 150px up (clears player controls)
        f"Style: Default,{font},56,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,"
        "0,0,0,0,100,100,0,0,1,5,1,2,80,80,150,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = [
        f"Dialogue: 0,{_ass_ts(s)},{_ass_ts(e)},Default,,0,0,0,,{_ass_text(t)}"
        for s, e, t in cues
    ]
    return head + "\n".join(lines) + "\n"


def font_for_language(language: str | None) -> str:
    """Installed Noto family for burned subtitles (Dockerfile: fonts-noto-core)."""
    lang = (language or "").lower()
    if lang.startswith("te"):
        return "Noto Sans Telugu"
    if lang.startswith("hi") or lang.startswith("mr"):
        return "Noto Sans Devanagari"
    if lang.startswith("ta"):
        return "Noto Sans Tamil"
    return "Noto Sans"
