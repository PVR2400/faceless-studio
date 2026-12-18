"""Lesson slides — 1920x1080 "board" slides for educational videos.

A lesson is structured data (see `normalize_lesson`): slides, each with items
(a Telugu/English text point, or a math expression) and the exact words the
voice speaks for each item. Every item becomes ONE scene whose slide shows the
items revealed so far, so a point appears exactly when its voice starts (the
renderer hard-cuts scenes back to back — the classic animated-PPT reveal).

Rendering (no AI, no cost, deterministic):
- text: an ASS script drawn by ffmpeg's `ass` filter with shaping=complex
  (libass + HarfBuzz) — the same path that renders Telugu thumbnails/subtitles
  correctly in production;
- math: matplotlib mathtext (LaTeX subset: fractions, roots, powers…) to
  transparent PNGs, overlaid by ffmpeg at positions we lay out here.
"""
from __future__ import annotations

import io
import json
import re
import subprocess
import tempfile
import unicodedata
from functools import lru_cache
from pathlib import Path

W, H = 1920, 1080

# Board theme (chalkboard green, chalk white, yellow highlight).
BG = "#10261C"
TITLE = "#FFE082"
TEXT = "#F2F2EC"
DIM = "#B9C6BF"
HILITE = "#FFD54F"
NOTE = "#80DEEA"
RULE = "#FFD54F"

X0, X1 = 130, 1790          # body left/right
TITLE_Y = 56
BODY_Y0, BODY_Y1 = 200, 1010
TEXT_SIZE = 66              # ASS font size of Telugu text (libass: line height)
NOTE_SIZE = 52
TITLE_SIZE = 80
MATH_PT = 34                # mathtext size in points (dpi 100 → ~47px em)
GAP = 26                    # vertical gap between items

SLIDE_TYPES = {"title", "points", "steps", "question", "summary", "cta"}

_FONT_DIRS = [
    "/usr/share/fonts/truetype/noto",
    "/usr/share/fonts/opentype/noto",
    "C:/Windows/Fonts",
]
_FONT_FILES = {
    ("te", False): ["NotoSansTelugu-Regular.ttf", "Nirmala.ttf", "gautami.ttf"],
    ("te", True): ["NotoSansTelugu-Bold.ttf", "NirmalaB.ttf", "gautamib.ttf"],
    ("la", False): ["NotoSans-Regular.ttf", "arial.ttf", "DejaVuSans.ttf"],
    ("la", True): ["NotoSans-Bold.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
}


# ---------------------------------------------------------------- lesson data

def _clean(s) -> str:
    return re.sub(r"[ \t]+", " ", str(s or "")).strip()


def normalize_lesson(raw) -> dict:
    """Coerce a lesson (dict or JSON string) into the canonical shape:
    {title, subject, class_name, slides:[{type,title,say,items:[{kind,show,note,say}]}]}"""
    data = json.loads(raw) if isinstance(raw, str) else dict(raw or {})
    slides = []
    for s in data.get("slides") or []:
        if not isinstance(s, dict):
            continue
        typ = s.get("type") if s.get("type") in SLIDE_TYPES else "points"
        items = []
        for it in s.get("items") or []:
            if not isinstance(it, dict):
                continue
            kind = "math" if it.get("kind") == "math" else "text"
            show = _clean(it.get("show"))
            say = _clean(it.get("say"))
            if not show and not say:
                continue
            if kind == "math" and show and not show.startswith("$"):
                show = f"${show.strip('$')}$"
            items.append({"kind": kind, "show": show, "note": _clean(it.get("note")), "say": say})
        slides.append({"type": typ, "title": _clean(s.get("title")), "say": _clean(s.get("say")), "items": items})
    return {
        "title": _clean(data.get("title")),
        "subject": _clean(data.get("subject")),
        "class_name": _clean(data.get("class_name")),
        "slides": slides,
    }


def expand_scenes(lesson: dict) -> list[dict]:
    """One scene per spoken unit: the slide intro (reveal 0) and each item
    (reveal k = items 1..k visible). Returns [{narration, slide, reveal, show}]."""
    out = []
    for i, s in enumerate(lesson["slides"]):
        if s["say"]:
            out.append({"narration": s["say"], "slide": i, "reveal": 0, "show": s["title"]})
        for k, it in enumerate(s["items"], start=1):
            if it["say"]:
                out.append({"narration": it["say"], "slide": i, "reveal": k, "show": it["show"]})
            elif out and out[-1]["slide"] == i:
                # Silent item: reveal it together with the previous spoken unit.
                out[-1]["reveal"] = k
    return out


def add_channel_cta(lesson: dict, intro: str | None, mid: str | None, end: str | None, channel_name: str = "") -> dict:
    """Channel intro / subscribe notes as slides: intro is spoken on the title
    slide (or a new title slide), mid/end get their own 'cta' board."""
    out = {**lesson, "slides": [dict(s) for s in lesson["slides"]]}
    slides = out["slides"]
    intro, mid, end = (intro or "").strip(), (mid or "").strip(), (end or "").strip()
    cta_title = "Like • Share • Subscribe"
    if intro:
        if slides and slides[0]["type"] == "title":
            slides[0]["say"] = f"{intro} {slides[0]['say']}".strip()
        else:
            slides.insert(0, {"type": "title", "title": out["title"], "say": intro, "items": []})
    if mid and len(slides) > 2:
        at = len(slides) // 2
        slides.insert(at, {"type": "cta", "title": cta_title, "say": mid,
                           "items": [{"kind": "text", "show": channel_name, "note": "", "say": ""}] if channel_name else []})
    if end:
        slides.append({"type": "cta", "title": cta_title, "say": end,
                       "items": [{"kind": "text", "show": channel_name, "note": "", "say": ""}] if channel_name else []})
    return out


def sanitize_math(lesson: dict) -> list[str]:
    """Turn math items mathtext can't render into readable plain text.
    Returns the expressions that were downgraded (for the job log)."""
    bad = []
    for s in lesson["slides"]:
        for it in s["items"]:
            if it["kind"] == "math" and it["show"] and not math_ok(it["show"]):
                bad.append(it["show"])
                it["kind"] = "text"
                it["show"] = math_to_plain(it["show"])
    return bad


# ---------------------------------------------------------------- math

def _mathtext_png(tex: str, color: str, pt: float) -> bytes:
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import mathtext
    from matplotlib.font_manager import FontProperties

    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    # Display-size fractions (inline \frac renders tiny numerators on video).
    tex = re.sub(r"\\(?:t)?frac(?=\s*\{)", r"\\dfrac", tex)
    mathtext.MathTextParser("path").parse(tex)  # raises ValueError on bad TeX
    fig = Figure(figsize=(1, 1))
    FigureCanvasAgg(fig)
    fig.text(0, 0, tex, fontproperties=FontProperties(size=pt), color=color)
    buf = io.BytesIO()
    fig.savefig(buf, dpi=100, format="png", transparent=True, bbox_inches="tight", pad_inches=0.08)
    return buf.getvalue()


def math_ok(tex: str) -> bool:
    """True when matplotlib mathtext can render this expression."""
    try:
        _mathtext_png(tex if tex.startswith("$") else f"${tex}$", "white", 20)
        return True
    except Exception:
        return False


def math_to_plain(tex: str) -> str:
    """Readable fallback for an expression mathtext can't parse."""
    s = tex.strip("$")
    s = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", r"(\1)/(\2)", s)
    s = re.sub(r"\\sqrt\{([^{}]*)\}", r"√(\1)", s)
    for a, b in {r"\pm": "±", r"\times": "×", r"\div": "÷", r"\cdot": "·", r"\leq": "≤",
                 r"\geq": "≥", r"\neq": "≠", r"\pi": "π", r"\theta": "θ", r"\Rightarrow": "⇒",
                 r"\circ": "°", "^2": "²", "^3": "³", r"\left": "", r"\right": ""}.items():
        s = s.replace(a, b)
    return re.sub(r"[\\{}]", "", s).strip()


def _png_size(data: bytes) -> tuple[int, int]:
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


# ---------------------------------------------------------------- text metrics

def _is_telugu(text: str) -> bool:
    return any(0x0C00 <= ord(c) <= 0x0C7F for c in text)


def font_name(text: str, bold: bool = False) -> str:
    return "Noto Sans Telugu" if _is_telugu(text) else "Noto Sans"


@lru_cache(maxsize=8)
def _font_path(script: str, bold: bool, extra_dir: str | None) -> str | None:
    dirs = ([extra_dir] if extra_dir else []) + _FONT_DIRS
    for name in _FONT_FILES[(script, bold)]:
        for d in dirs:
            p = Path(d) / name
            if p.exists():
                return str(p)
    return None


def _runs(text: str) -> list[tuple[bool, str]]:
    """Split into (is_telugu, segment) runs; spaces/punctuation stay with the
    current run so fonts only switch at real script boundaries."""
    runs: list[tuple[bool, str]] = []
    for ch in text:
        te = 0x0C00 <= ord(ch) <= 0x0C7F
        neutral = not te and not ch.isalnum()
        if runs and (neutral or runs[-1][0] == te):
            runs[-1] = (runs[-1][0], runs[-1][1] + ch)
        else:
            runs.append((te, ch))
    return runs


@lru_cache(maxsize=8)
def _ft_metrics(path: str) -> tuple[int, int]:
    from matplotlib.ft2font import FT2Font

    f = FT2Font(path)
    return f.units_per_EM, max(1, f.ascender - f.descender)


def latin_scale(bold: bool = False, fonts_dir: str | None = None) -> float:
    """ASS size factor for Latin runs so their em matches the Telugu em
    (libass sizes each font by its own ascender+descender)."""
    te = _font_path("te", bold, fonts_dir)
    la = _font_path("la", bold, fonts_dir)
    if not te or not la:
        return 0.8
    try:
        u_te, a_te = _ft_metrics(te)
        u_la, a_la = _ft_metrics(la)
        return (a_la / u_la) / (a_te / u_te)
    except Exception:
        return 0.8


def _run_width(seg: str, te: bool, size: float, bold: bool, fonts_dir: str | None) -> float:
    path = _font_path("te" if te else "la", bold, fonts_dir)
    if path:
        try:
            import warnings

            from matplotlib.ft2font import FT2Font

            upm, asc = _ft_metrics(path)
            f = FT2Font(path)
            f.set_size(size * upm / asc, 72)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                f.set_text(seg, 0.0)
            return f.get_width_height()[0] / 64.0
        except Exception:
            pass
    base = sum(1 for c in seg if not unicodedata.category(c).startswith("M"))
    return base * size * 0.62


def text_width(text: str, size: float, bold: bool = False, fonts_dir: str | None = None) -> float:
    """Pixel width of `text` at Telugu ASS size `size` (unshaped advances,
    which slightly over-estimate shaped Telugu — safe for layout)."""
    ls = latin_scale(bold, fonts_dir)
    return sum(
        _run_width(seg, te, size if te else size * ls, bold, fonts_dir) for te, seg in _runs(text)
    )


def wrap_text(text: str, size: float, width: float, bold: bool = False, fonts_dir: str | None = None) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        cand = f"{cur} {w}".strip()
        if cur and text_width(cand, size, bold, fonts_dir) > width:
            lines.append(cur)
            cur = w
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines or [""]


def line_height(size: float) -> float:
    return size * 1.18


# ---------------------------------------------------------------- ASS helpers

def _ass_color(hex_rgb: str, alpha: int = 0) -> str:
    h = hex_rgb.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def _esc(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


_FONTS_DIR: str | None = None  # set per render (local test fonts)


def _event(x: float, y: float, text: str, size: float, color: str, bold: bool = False, align: int = 7) -> str:
    ls = latin_scale(bold, _FONTS_DIR)
    body = "".join(
        f"{{\\fn{'Noto Sans Telugu' if te else 'Noto Sans'}\\fs{int(round(size if te else size * ls))}}}{_esc(seg)}"
        for te, seg in _runs(text)
    )
    tags = f"{{\\an{align}\\pos({int(x)},{int(y)})\\b{1 if bold else 0}\\c{_ass_color(color)}}}"
    return f"Dialogue: 1,0:00:00.00,0:00:05.00,Board,,0,0,0,,{tags}{body}"


def _rect(x: float, y: float, w: float, h: float, color: str, alpha: int = 0) -> str:
    return (
        f"Dialogue: 0,0:00:00.00,0:00:05.00,Board,,0,0,0,,"
        f"{{\\an7\\pos({int(x)},{int(y)})\\bord0\\shad0\\c{_ass_color(color)}\\1a&H{alpha:02X}&\\p1}}"
        f"m 0 0 l {int(w)} 0 l {int(w)} {int(h)} l 0 {int(h)}{{\\p0}}"
    )


def _ass_doc(events: list[str]) -> str:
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
        "Style: Board,Noto Sans,54,&H00FFFFFF,&H00FFFFFF,&H80000000,&H00000000,"
        "0,0,0,0,100,100,0,0,1,0,2,7,0,0,0,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        *events,
        "",
    ])


# ---------------------------------------------------------------- layout

def _layout(lesson: dict, slide_idx: int, reveal: int, fonts_dir: str | None):
    """Returns (ass_events, overlays[(png_bytes, x, y)])."""
    slide = lesson["slides"][slide_idx]
    typ = slide["type"]
    events: list[str] = []
    overlays: list[tuple[bytes, int, int]] = []

    if typ in ("title", "cta"):
        heading = slide["title"] or lesson["title"]
        sub = " · ".join(p for p in (lesson.get("class_name"), lesson.get("subject")) if p)
        lines = wrap_text(heading, 96, 1500, True, fonts_dir)[:3]
        block = len(lines) * line_height(96)
        y = H / 2 - block / 2 - 40
        for ln in lines:
            events.append(_event(W / 2, y, ln, 96, TITLE, True, align=8))
            y += line_height(96)
        events.append(_rect(W / 2 - 220, y + 18, 440, 6, RULE))
        y += 50
        shown = slide["items"] if typ == "cta" else []
        for it in shown:
            for ln in wrap_text(it["show"], 52, 1500, False, fonts_dir)[:2]:
                events.append(_event(W / 2, y, ln, 52, TEXT, False, align=8))
                y += line_height(52)
        if sub and typ == "title":
            events.append(_event(W / 2, y + 10, sub, 56, NOTE, False, align=8))
        return events, overlays

    # Header
    title = slide["title"] or lesson["title"]
    t_lines = wrap_text(title, TITLE_SIZE, 1480, True, fonts_dir)[:2]
    y = TITLE_Y
    for ln in t_lines:
        events.append(_event(X0 - 20, y, ln, TITLE_SIZE, TITLE, True))
        y += line_height(TITLE_SIZE)
    rule_y = max(int(y) + 14, 160)
    events.append(_rect(X0 - 20, rule_y, X1 - X0 + 40, 5, RULE))
    body_y0 = rule_y + 40

    # Items 1..reveal, newest highlighted. Build blocks first, then keep the
    # newest ones that fit (older ones scroll off the top like a real board).
    blocks = []
    for j, it in enumerate(slide["items"][:reveal]):
        current = j == reveal - 1
        color = HILITE if current else (TEXT if typ != "summary" else TEXT)
        if not current:
            color = DIM if typ == "steps" else TEXT
        prefix = f"{j + 1}." if typ == "steps" else ("•" if typ in ("points", "summary") else "")
        indent = 70 if prefix else 0
        avail = X1 - X0 - indent
        parts = []  # (kind, payload, dx, dy, h)
        h = 0.0
        if it["kind"] == "math" and it["show"]:
            pt = MATH_PT
            png = None
            try:
                png = _mathtext_png(it["show"], color, pt)
                w_, h_ = _png_size(png)
                if w_ > avail:
                    pt = max(18, pt * avail / w_ * 0.98)
                    png = _mathtext_png(it["show"], color, pt)
                    w_, h_ = _png_size(png)
            except Exception:
                png = None
            if png is not None:
                parts.append(("png", png, 0, 0, h_))
                h = max(h_, line_height(TEXT_SIZE) * 0.8)
                if it["note"]:
                    nw = text_width(it["note"], NOTE_SIZE, False, fonts_dir)
                    if w_ + 60 + nw <= avail:
                        parts.append(("note", it["note"], w_ + 60, max(0, (h_ - line_height(NOTE_SIZE)) / 2), 0))
                    else:
                        lines = wrap_text(it["note"], NOTE_SIZE, avail, False, fonts_dir)
                        for ln in lines:
                            parts.append(("note", ln, 0, h + 6, 0))
                            h += line_height(NOTE_SIZE)
            else:
                lines = wrap_text(math_to_plain(it["show"]), TEXT_SIZE, avail, False, fonts_dir)
                for ln in lines:
                    parts.append(("text", ln, 0, h, 0))
                    h += line_height(TEXT_SIZE)
        else:
            lines = wrap_text(it["show"], TEXT_SIZE, avail, False, fonts_dir)
            for ln in lines:
                parts.append(("text", ln, 0, h, 0))
                h += line_height(TEXT_SIZE)
            if it["note"]:
                for ln in wrap_text(it["note"], NOTE_SIZE, avail, False, fonts_dir):
                    parts.append(("note", ln, 0, h + 4, 0))
                    h += line_height(NOTE_SIZE)
        blocks.append({"prefix": prefix, "indent": indent, "parts": parts, "h": h, "color": color, "current": current})

    room = BODY_Y1 - body_y0
    keep, used = [], 0.0
    for b in reversed(blocks):
        need = b["h"] + (GAP if keep else 0)
        if keep and used + need > room:
            break
        keep.insert(0, b)
        used += need

    y = body_y0
    for b in keep:
        if b["current"]:
            events.append(_rect(X0 - 34, y + 4, 8, max(40, b["h"] - 8), HILITE))
        if b["prefix"]:
            events.append(_event(X0, y, b["prefix"], TEXT_SIZE, b["color"], True))
        for kind, payload, dx, dy, _ in b["parts"]:
            x = X0 + b["indent"] + dx
            if kind == "png":
                overlays.append((payload, int(x), int(y + dy)))
            elif kind == "text":
                events.append(_event(x, y + dy, payload, TEXT_SIZE, b["color"]))
            else:
                events.append(_event(x, y + dy, payload, NOTE_SIZE, NOTE))
        y += b["h"] + GAP
    return events, overlays


def render_slide_png(lesson: dict, slide_idx: int, reveal: int, fonts_dir: str | None = None) -> bytes:
    """Render one board state (slide `slide_idx`, items 1..`reveal`) to PNG bytes."""
    global _FONTS_DIR
    _FONTS_DIR = fonts_dir
    events, overlays = _layout(lesson, slide_idx, reveal, fonts_dir)
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        ass = tdp / "slide.ass"
        ass.write_text(_ass_doc(events), encoding="utf-8")
        inputs = ["-f", "lavfi", "-i", f"color=c=0x{BG.lstrip('#')}:s={W}x{H}:d=1"]
        for n, (png, _, _) in enumerate(overlays):
            p = tdp / f"m{n}.png"
            p.write_bytes(png)
            inputs += ["-i", str(p)]
        ass_path = ass.as_posix().replace(":", "\\:")
        fd = ""
        if fonts_dir:
            fd = ":fontsdir='" + Path(fonts_dir).as_posix().replace(":", "\\:") + "'"
        chain = [f"[0:v]ass='{ass_path}':shaping=complex{fd}[b0]"]
        prev = "b0"
        for n, (_, x, y) in enumerate(overlays, start=1):
            chain.append(f"[{prev}][{n}:v]overlay={x}:{y}[b{n}]")
            prev = f"b{n}"
        out = tdp / "slide.png"
        r = subprocess.run(
            ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(chain),
             "-map", f"[{prev}]", "-frames:v", "1", str(out)],
            capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120,
        )
        if r.returncode != 0 or not out.exists():
            raise RuntimeError(f"Slide render failed: {r.stderr[-800:]}")
        return out.read_bytes()
