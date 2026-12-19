"""Lesson slides — 1920x1080 board slides for educational videos.

A lesson is structured data (see `normalize_lesson`): slides, each with items
(a Telugu/English text point, or a math expression) and the exact words the
voice speaks for each item. Every item becomes ONE scene whose slide shows the
items revealed so far, so a point appears exactly when its voice starts.

Themes:
- "board": green chalkboard, clean Noto fonts; the new item appears with a cut.
- "whiteboard": white board, handwriting fonts (Timmana Telugu + Kalam Latin
  and maths) and a marker pen that WRITES the new item while the voice speaks
  (`render_slide` returns the ink boxes; assemble.py animates the reveal).

Rendering (no AI, no cost, deterministic):
- text: an ASS script drawn by ffmpeg's `ass` filter with shaping=complex
  (libass + HarfBuzz), which shapes Telugu conjuncts correctly;
- math: matplotlib mathtext (fractions, roots, powers…) to transparent PNGs,
  overlaid by ffmpeg at positions laid out here.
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
ASSETS = Path(__file__).resolve().parent.parent / "assets"
FONTS_DIR = ASSETS / "fonts"  # bundled OFL handwriting fonts (Timmana, Kalam)
PEN_PNG = ASSETS / "pen.png"
PEN_TIP = (10, 190)  # felt-tip pixel inside pen.png

THEMES: dict[str, dict] = {
    "board": {
        "bg": "#10261C", "title": "#FFE082", "text": "#F2F2EC", "dim": "#B9C6BF",
        "current": "#FFD54F", "bar": "#FFD54F", "note": "#80DEEA", "rule": "#FFD54F",
        "te": "Noto Sans Telugu", "la": "Noto Sans", "math_font": None, "title_bold": True,
        "files": {
            ("te", False): ["NotoSansTelugu-Regular.ttf", "Nirmala.ttf", "gautami.ttf"],
            ("te", True): ["NotoSansTelugu-Bold.ttf", "NirmalaB.ttf", "gautamib.ttf"],
            ("la", False): ["NotoSans-Regular.ttf", "arial.ttf", "DejaVuSans.ttf"],
            ("la", True): ["NotoSans-Bold.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
        },
        "animate": False,
    },
    "whiteboard": {
        "bg": "#FBFBF8", "title": "#1A3A8F", "text": "#1F1F1F", "dim": "#3A3A3A",
        "current": "#1565C0", "bar": "#E53935", "note": "#2E7D32", "rule": "#E53935",
        "te": "Timmana", "la": "Kalam", "math_font": "Kalam", "title_bold": False,
        "files": {
            ("te", False): ["Timmana-Regular.ttf"],
            ("te", True): ["Timmana-Regular.ttf"],
            ("la", False): ["Kalam-Regular.ttf"],
            ("la", True): ["Kalam-Bold.ttf"],
        },
        "animate": True,
    },
}
# Colourful: dark glowing board, every point in its own bright colour (handwritten).
THEMES["colour"] = {
    **THEMES["whiteboard"],
    "bg": "#0F1B3D", "title": "#FFD54F", "text": "#E3F2FD", "dim": "#E3F2FD",
    "current": "#FFFFFF", "bar": "#FF7043", "note": "#80DEEA", "rule": "#FF4081",
    "title_bold": True,
    "palette": ["#4FC3F7", "#AED581", "#FFB74D", "#F48FB1", "#CE93D8", "#FFF176", "#80CBC4"],
    "decor": True,
}
# Full-screen pictures (facts videos): scenes are built by services/picture_scenes.py;
# board drawing falls back to the colourful look if ever needed.
THEMES["pictures"] = {**THEMES["colour"]}
DEFAULT_THEME = "whiteboard"

X0, X1 = 130, 1790          # body left/right
TEACHER_X1 = 1440           # body right edge when the animated teacher stands bottom-right
# Visual-aid panel (animation / picture) beside the text: left of the teacher,
# or larger on the right when there is no teacher. (x, y, w, h)
PANEL_TEACHER = (1000, 205, 460, 345)
PANEL_FULL = (1110, 205, 680, 510)
TEACHERS = ("female", "male")
# Classroom student (asks doubts, answers, cracks a joke): stands in the middle
# at the bottom (render/teacher.py draws + animates it). Their lines are not
# written on the board — they appear in a speech bubble above the student.
STUDENTS = ("boy", "girl")
STUDENT_CX, STUDENT_TOP = 800, 640   # matches teacher.STUDENT_CX / H - SH
BUBBLE_SIZE = 50
# Student voice (Sarvam bulbul:v3, a little faster = younger feel).
STUDENT_VOICES = {"boy": {"model": "bulbul:v3", "id": "aayan", "pace": 1.08},
                  "girl": {"model": "bulbul:v3", "id": "suhani", "pace": 1.08}}
TITLE_Y = 56
BODY_Y0, BODY_Y1 = 200, 1010
TEXT_SIZE = 66              # ASS font size of Telugu text (libass: line height)
NOTE_SIZE = 52
TITLE_SIZE = 80
MATH_PT = 34                # mathtext size in points (dpi 100 → ~47px em)
GAP = 26                    # vertical gap between items

SLIDE_TYPES = {"title", "points", "steps", "question", "summary", "cta"}

_SYSTEM_FONT_DIRS = [
    "/usr/share/fonts/truetype/noto",
    "/usr/share/fonts/opentype/noto",
    "C:/Windows/Fonts",
]


# ---------------------------------------------------------------- lesson data

def _clean(s) -> str:
    return re.sub(r"[ \t]+", " ", str(s or "")).strip()


LESSON_LANGUAGES = ("en-IN", "te-IN")
# "chapter" = syllabus lesson (default); "facts" = countdown facts video.
LESSON_FORMATS = ("chapter", "facts", "story")
DEFAULT_LESSON_LANGUAGE = "en-IN"


def video_language(video, channel_language: str | None) -> str:
    """Language a video is written/voiced in: a lesson's own language
    (new lessons are English) or else the channel's language."""
    if getattr(video, "kind", None) == "lesson" and getattr(video, "lesson", None):
        try:
            lang = (json.loads(video.lesson) or {}).get("language")
        except Exception:
            lang = None
        if lang in LESSON_LANGUAGES:
            return lang
    return channel_language or "te-IN"



# Lesson syllabus (drives the Claude prompts). Older lessons have none = AP/TS SSC.
SYLLABI: dict[str, str] = {
    "cbse": "CBSE (NCERT textbooks, current rationalised syllabus)",
    "ap_ts": "Andhra Pradesh / Telangana SSC (SCERT)",
}
DEFAULT_SYLLABUS = "ap_ts"

TTS_MODELS = ("bulbul:v3", "bulbul:v4-flash")
_VOICE_ID = re.compile(r"^[a-z0-9_]{2,40}$")


def clean_voice(raw) -> dict | None:
    """Teacher voice {"model", "id", "pace"?} (Sarvam), or None = channel default."""
    if not isinstance(raw, dict):
        return None
    model = raw.get("model")
    vid = str(raw.get("id") or "").strip().lower()
    if model not in TTS_MODELS or not _VOICE_ID.match(vid):
        return None
    out = {"model": model, "id": vid}
    try:
        pace = round(float(raw.get("pace")), 2)
        if 0.5 <= pace <= 2.0 and pace != 1.0:
            out["pace"] = pace
    except (TypeError, ValueError):
        pass
    return out


# Spoken words per minute at pace 1.0 (Sarvam Bulbul, classroom style). The
# video length is just the voice length, so this sets the lesson's word target.
LESSON_WPM = {"en": 140, "te": 105}


def lesson_target_words(minutes: float, language: str, pace: float = 1.0) -> int:
    wpm = LESSON_WPM["en" if (language or "").startswith("en") else "te"]
    return int(round(max(1.0, float(minutes)) * wpm * max(0.5, min(2.0, float(pace or 1.0)))))


def spoken_words(lesson: dict) -> int:
    """Words the teacher speaks (all say fields) — drives the video length."""
    n = 0
    for s in lesson.get("slides") or []:
        n += len((s.get("say") or "").split())
        for it in s.get("items") or []:
            n += len((it.get("say") or "").split())
    return n


def insert_extra_slides(lesson: dict, extra: list[dict]) -> dict:
    """Put extension slides after the last worked example (or before practice/summary)."""
    slides = list(lesson["slides"])
    pos = None
    for i, s in enumerate(slides):
        if s["type"] == "steps":
            pos = i + 1
    if pos is None:
        pos = next((i for i, s in enumerate(slides) if s["type"] in ("question", "summary")), len(slides))
    return {**lesson, "slides": slides[:pos] + list(extra) + slides[pos:]}


# Pauses after each spoken step so students can read / copy (render pads the
# scene's audio with silence). Level multiplies the base pause per item kind.
PAUSE_LEVELS = {"off": 0.0, "short": 0.6, "normal": 1.0, "long": 1.6}
DEFAULT_PAUSE = "normal"


def scene_pause(lesson: dict, spec: dict, level: str | None = None) -> float:
    """Seconds of silence after a lesson scene ({slide, reveal})."""
    try:
        _items = lesson["slides"][int(spec.get("slide", 0))].get("items") or []
        _rv = int(spec.get("reveal", 0))
        if 0 < _rv <= len(_items) and isinstance(_items[_rv - 1].get("quiz"), dict):
            from app.services.quiz import QUIZ_SECONDS

            return QUIZ_SECONDS  # facts quiz: the silent 3-2-1 countdown (any pause level)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        pass
    mult = PAUSE_LEVELS.get(level or lesson.get("pause") or DEFAULT_PAUSE, 1.0)
    if not mult:
        return 0.0
    try:
        si, rv = int(spec.get("slide", 0)), int(spec.get("reveal", 0))
        slide = lesson["slides"][si]
    except (KeyError, IndexError, TypeError, ValueError):
        return 0.0
    typ = slide.get("type")
    if typ == "cta":
        base = 0.3
    elif rv == 0:
        base = 0.6 if typ == "title" else 0.5
    else:
        items = slide.get("items") or []
        item = items[rv - 1] if 0 < rv <= len(items) else {}
        base = 0.9 if item.get("kind") == "math" else 0.45
        if typ == "question" and rv == 1:
            base = 2.5  # "pause and try it yourself"
        elif typ == "steps" and rv == len(items):
            base += 0.5  # let the final answer sink in
    return round(base * mult, 2)


def _fmt_ts(sec: float) -> str:
    sec = int(sec)
    h, m, s_ = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h}:{m:02d}:{s_:02d}" if h else f"{m}:{s_:02d}"


_CONT = re.compile(r"\s*\((?:continued|cont\.?|కొనసాగింపు)\)\s*$", re.I)


def lesson_chapters(lesson: dict, timed: list[tuple[dict, float]]) -> list[tuple[float, str]]:
    """YouTube chapters from slide starts. `timed` = [(scene.slide spec, seconds incl. pause)]
    in scene order. Rules: first at 0:00, each >= 10 s, at least 3 — else []."""
    slides = lesson.get("slides") or []
    marks: list[list] = []  # [start, title]
    t = 0.0
    last_slide = None
    for spec, dur in timed:
        si = spec.get("slide") if isinstance(spec, dict) else None
        if si is not None and si != last_slide and 0 <= int(si) < len(slides):
            sl = slides[int(si)]
            last_slide = si
            if sl.get("type") != "cta":
                title = "Introduction" if sl.get("type") == "title" else _CONT.sub("", sl.get("title") or "").strip()
                if title and (not marks or marks[-1][1] != title):
                    marks.append([t, title[:80]])
        t += max(0.0, float(dur or 0))
    if not marks:
        return []
    marks[0][0] = 0.0
    # Drop chapters shorter than 10 s (their time joins the previous one).
    out: list[list] = []
    for i, (start, title) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else t
        if out and end - start < 10:
            continue
        out.append([start, title])
    # Re-check the gaps after dropping (a kept chapter may now be < 10 s).
    clean: list[list] = []
    for i, (start, title) in enumerate(out):
        end = out[i + 1][0] if i + 1 < len(out) else t
        if clean and end - start < 10:
            continue
        clean.append([start, title])
    return [(st, ti) for st, ti in clean] if len(clean) >= 3 else []


def scene_timing(lesson: dict, scenes, level: str | None = None) -> list[tuple[dict, float]]:
    """[(slide spec, seconds incl. pause)] for lesson scenes (DB rows), in order.
    `level` = the pause level of the rendered video (older renders had none)."""
    out = []
    for s in sorted(scenes, key=lambda x: x.order or 0):
        try:
            spec = json.loads(s.slide) if s.slide else {}
        except Exception:
            spec = {}
        dur = float(s.audio_duration or 0.0)
        out.append((spec, dur + (scene_pause(lesson, spec, level) if spec else 0.0)))
    return out


CHAPTERS_HEAD = "⏱ Chapters"
_CH_BLOCK = re.compile(r"\n*" + re.escape(CHAPTERS_HEAD) + r"\n(?:\d+:\d{2}(?::\d{2})? [^\n]*(?:\n|$))+")


def with_chapters(description: str, chapters: list[tuple[float, str]]) -> str:
    """Add (or replace) the chapter timestamps block, above the hashtags."""
    desc = _CH_BLOCK.sub("\n", description or "").rstrip()
    if not chapters:
        return desc
    block = CHAPTERS_HEAD + "\n" + "\n".join(f"{_fmt_ts(st)} {ti}" for st, ti in chapters)
    lines = desc.split("\n")
    k = len(lines)
    while k > 0 and lines[k - 1].strip().startswith("#"):
        k -= 1
    if k == len(lines):
        return f"{desc}\n\n{block}" if desc else block
    head = "\n".join(lines[:k]).rstrip()
    tags = "\n".join(lines[k:])
    return f"{head}\n\n{block}\n\n{tags}" if head else f"{block}\n\n{tags}"


def syllabus_label(lesson_or_key) -> str:
    key = lesson_or_key.get("syllabus") if isinstance(lesson_or_key, dict) else lesson_or_key
    return SYLLABI.get(key or DEFAULT_SYLLABUS, SYLLABI[DEFAULT_SYLLABUS])


def normalize_lesson(raw) -> dict:
    """Coerce a lesson (dict or JSON string) into the canonical shape:
    {title, subject, class_name, theme, teacher, slides:[{type,title,say,items:[{kind,show,note,say}]}]}"""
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
            item = {"kind": kind, "show": show, "note": _clean(it.get("note")), "say": say}
            if it.get("speaker") == "student":
                # A student's line: spoken by the student, shown in a bubble (no visuals, no maths).
                items.append({"kind": "text", "show": _clean(it.get("show")).strip("$") or say, "note": "",
                              "say": say, "speaker": "student"})
                continue
            if kind == "math" and isinstance(it.get("check"), dict):
                item["check"] = it["check"]  # SymPy verification result (math_check)
            # Visual aid beside the board: a built-in animation or a cartoon picture.
            if isinstance(it.get("anim"), str) and it["anim"].strip():
                from app.services.lesson_anim import parse_anim

                if parse_anim(it["anim"]):
                    item["anim"] = it["anim"].strip()[:120]
            elif isinstance(it.get("picture"), str) and it["picture"].strip():
                item["picture"] = _clean(it["picture"])[:300]
                if isinstance(it.get("picture_url"), str) and it["picture_url"]:
                    item["picture_url"] = it["picture_url"]
            if isinstance(it.get("char"), str) and it["char"].strip():
                # Web series line: who speaks it and how (services/series.py).
                item["char"] = it["char"].strip()[:40]
                if isinstance(it.get("emotion"), str) and it["emotion"].strip():
                    item["emotion"] = it["emotion"].strip().lower()[:20]
                if isinstance(it.get("tts"), str) and it["tts"].strip():
                    item["tts"] = " ".join(it["tts"].split())[:700]  # acted text with [audio tags]
            if it.get("quiz"):
                from app.services.quiz import parse_quiz

                _q = parse_quiz(it["quiz"])
                if _q:
                    item["quiz"] = _q  # facts "guess first" moment (services/quiz.py)
            items.append(item)
        slide = {"type": typ, "title": _clean(s.get("title")), "say": _clean(s.get("say")), "items": items}
        for k in ("bg", "bg_url", "blocking"):  # web series scene: background prompt/picture, who does what
            if isinstance(s.get(k), str) and s[k].strip():
                slide[k] = s[k].strip()[:500]
        if isinstance(s.get("shots"), dict):  # web series: {character id: picture of them in this scene}
            slide["shots"] = {str(k)[:40]: str(v)[:500] for k, v in s["shots"].items()
                              if isinstance(v, str) and v}
        slides.append(slide)
    theme = data.get("theme") if data.get("theme") in THEMES else DEFAULT_THEME
    teacher = data.get("teacher") if data.get("teacher") in TEACHERS else None
    language = data.get("language") if data.get("language") in LESSON_LANGUAGES else None
    extra = {k: data[k] for k in ("notes_token", "notes_url", "qbank_url") if isinstance(data.get(k), str) and data[k]}
    if isinstance(data.get("qbank"), dict):
        extra["qbank"] = data["qbank"]  # paid question bank (services/question_bank.py)
    if data.get("syllabus") in SYLLABI:
        extra["syllabus"] = data["syllabus"]
    if isinstance(data.get("thumb"), dict):
        extra["thumb"] = {k: _clean(data["thumb"].get(k))[:60] for k in ("title", "tag")}
    if data.get("pause") in PAUSE_LEVELS:
        extra["pause"] = data["pause"]
    if data.get("rendered_pause") in PAUSE_LEVELS:
        extra["rendered_pause"] = data["rendered_pause"]  # pause level baked into the rendered MP4
    if isinstance(data.get("target_minutes"), (int, float)) and data["target_minutes"] > 0:
        extra["target_minutes"] = data["target_minutes"]
    if clean_voice(data.get("voice")):
        extra["voice"] = clean_voice(data["voice"])  # teacher voice for every scene
    if data.get("student") in STUDENTS:
        extra["student"] = data["student"]
    if data.get("format") in LESSON_FORMATS:
        extra["format"] = data["format"]
    if isinstance(data.get("facts_count"), int) and 5 <= data["facts_count"] <= 15:
        extra["facts_count"] = data["facts_count"]
    # Facts: seconds per fact, series + Part number, recent-events (web research) mode.
    if isinstance(data.get("fact_seconds"), (int, float)) and 45 <= data["fact_seconds"] <= 240:
        extra["fact_seconds"] = int(data["fact_seconds"])
    if isinstance(data.get("series"), str) and data["series"]:
        extra["series"] = data["series"][:200]
    if isinstance(data.get("part"), int) and data["part"] > 0:
        extra["part"] = data["part"]
    if data.get("recent") is True:
        extra["recent"] = True
    if isinstance(data.get("quiz"), bool):
        extra["quiz"] = data["quiz"]
    if data.get("auto_make") is True:
        extra["auto_make"] = True  # web series: script -> voice -> slides -> render by itself
    for k in ("series_id", "episode"):  # web series episode
        if isinstance(data.get(k), int) and data[k] > 0:
            extra[k] = data[k]
    if isinstance(data.get("episode_title"), str) and data["episode_title"]:
        extra["episode_title"] = data["episode_title"][:120]
    if isinstance(data.get("shorts"), list):
        extra["shorts"] = [s for s in data["shorts"] if isinstance(s, dict)][:20]  # fact Shorts (fact_shorts.py)
    return {
        **extra,
        "language": language,
        "title": _clean(data.get("title")),
        "subject": _clean(data.get("subject")),
        "class_name": _clean(data.get("class_name")),
        "theme": theme,
        "teacher": teacher,
        "slides": slides,
    }


def student_variant(lesson: dict) -> str:
    """The classroom student: the lesson's choice, else a girl with a male
    teacher and a boy otherwise (so the two voices sound different)."""
    if lesson.get("student") in STUDENTS:
        return lesson["student"]
    return "girl" if lesson.get("teacher") == "male" else "boy"


def scene_student(lesson: dict, spec: dict) -> str | None:
    """Student variant when this scene ({slide, reveal}) is a student's line."""
    try:
        si, rv = int(spec.get("slide", 0)), int(spec.get("reveal", 0))
        items = lesson["slides"][si]["items"]
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        return None
    if 0 < rv <= len(items) and items[rv - 1].get("speaker") == "student":
        return student_variant(lesson)
    return None


def student_voice(lesson: dict) -> dict:
    return dict(STUDENT_VOICES[student_variant(lesson)])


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
    name_items = [{"kind": "text", "show": channel_name, "note": "", "say": ""}] if channel_name else []
    if intro:
        if slides and slides[0]["type"] == "title":
            slides[0]["say"] = f"{intro} {slides[0]['say']}".strip()
        else:
            slides.insert(0, {"type": "title", "title": out["title"], "say": intro, "items": []})
    if mid and len(slides) > 2:
        slides.insert(len(slides) // 2, {"type": "cta", "title": cta_title, "say": mid, "items": list(name_items)})
    if end:
        slides.append({"type": "cta", "title": cta_title, "say": end, "items": list(name_items)})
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

@lru_cache(maxsize=4)
def _register_font_file(path: str) -> None:
    from matplotlib import font_manager

    font_manager.fontManager.addfont(path)


def _mathtext_png(tex: str, color: str, pt: float, font: str | None = None, dpi: int = 100) -> bytes:
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import mathtext, rc_context
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.font_manager import FontProperties

    # Display-size fractions (inline \frac renders tiny numerators on video).
    tex = re.sub(r"\\(?:t)?frac(?=\s*\{)", r"\\dfrac", tex)
    rc = {}
    if font:
        for f in FONTS_DIR.glob(f"{font}-*.ttf"):
            _register_font_file(str(f))
        rc = {
            "mathtext.fontset": "custom",
            "mathtext.rm": font,
            "mathtext.it": font,
            "mathtext.bf": f"{font}:bold",
            "mathtext.sf": font,
            "mathtext.fallback": "stixsans",
        }
    with rc_context(rc):
        mathtext.MathTextParser("path").parse(tex)  # raises ValueError on bad TeX
        fig = Figure(figsize=(1, 1))
        FigureCanvasAgg(fig)
        fig.text(0, 0, tex, fontproperties=FontProperties(size=pt), color=color)
        buf = io.BytesIO()
        fig.savefig(buf, dpi=dpi, format="png", transparent=True, bbox_inches="tight", pad_inches=0.08)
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
    for _ in range(4):  # innermost first, so nested groups resolve
        s = re.sub(r"\\sqrt\{([^{}]*)\}", r"√(\1)", s)
        s = re.sub(r"\\[dt]?frac\{([^{}]*)\}\{([^{}]*)\}", r"(\1)/(\2)", s)
    s = re.sub(r"\\mathrm\{([^{}]*)\}", r"\1", s).replace(r"\quad", "  ").replace(r"\,", " ")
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


@lru_cache(maxsize=32)
def _font_path(theme: str, script: str, bold: bool, extra_dir: str | None) -> str | None:
    dirs = ([extra_dir] if extra_dir else []) + [str(FONTS_DIR)] + _SYSTEM_FONT_DIRS
    for name in THEMES[theme]["files"][(script, bold)]:
        for d in dirs:
            p = Path(d) / name
            if p.exists():
                return str(p)
    return None


@lru_cache(maxsize=16)
def _ft_metrics(path: str) -> tuple[int, int]:
    from matplotlib.ft2font import FT2Font

    f = FT2Font(path)
    return f.units_per_EM, max(1, f.ascender - f.descender)


def latin_scale(theme: str = "board", bold: bool = False, fonts_dir: str | None = None) -> float:
    """ASS size factor for Latin runs so their em matches the Telugu em
    (libass sizes each font by its own ascender+descender)."""
    te = _font_path(theme, "te", bold, fonts_dir)
    la = _font_path(theme, "la", bold, fonts_dir)
    if not te or not la:
        return 0.8
    try:
        u_te, a_te = _ft_metrics(te)
        u_la, a_la = _ft_metrics(la)
        return (a_la / u_la) / (a_te / u_te)
    except Exception:
        return 0.8


def _run_width(seg: str, te: bool, size: float, theme: str, bold: bool, fonts_dir: str | None) -> float:
    path = _font_path(theme, "te" if te else "la", bold, fonts_dir)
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


def text_width(text: str, size: float, theme: str = "board", bold: bool = False, fonts_dir: str | None = None) -> float:
    """Pixel width of `text` at Telugu ASS size `size` (unshaped advances,
    which slightly over-estimate shaped Telugu — safe for layout)."""
    ls = latin_scale(theme, bold, fonts_dir)
    return sum(
        _run_width(seg, te, size if te else size * ls, theme, bold, fonts_dir) for te, seg in _runs(text)
    )


def wrap_text(text: str, size: float, width: float, theme: str = "board", bold: bool = False,
              fonts_dir: str | None = None) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        cand = f"{cur} {w}".strip()
        if cur and text_width(cand, size, theme, bold, fonts_dir) > width:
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


def _rect(x: float, y: float, w: float, h: float, color: str, alpha: int = 0) -> str:
    return (
        f"Dialogue: 0,0:00:00.00,0:00:05.00,Board,,0,0,0,,"
        f"{{\\an7\\pos({int(x)},{int(y)})\\bord0\\shad0\\c{_ass_color(color)}\\1a&H{alpha:02X}&\\p1}}"
        f"m 0 0 l {int(w)} 0 l {int(w)} {int(h)} l 0 {int(h)}{{\\p0}}"
    )


def _ass_doc(events: list[str], shadow: bool) -> str:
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
        f"0,0,0,0,100,100,0,0,1,0,{2 if shadow else 0},7,0,0,0,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        *events,
        "",
    ])


# ---------------------------------------------------------------- layout

class _Ctx:
    """Per-render theme + font lookup (keeps helper signatures short)."""

    def __init__(self, theme: str, fonts_dir: str | None):
        self.name = theme
        self.t = THEMES[theme]
        self.fonts_dir = fonts_dir

    def width(self, text: str, size: float, bold: bool = False) -> float:
        return text_width(text, size, self.name, bold, self.fonts_dir)

    def wrap(self, text: str, size: float, width: float, bold: bool = False) -> list[str]:
        return wrap_text(text, size, width, self.name, bold, self.fonts_dir)

    def event(self, x: float, y: float, text: str, size: float, color: str, bold: bool = False, align: int = 7) -> str:
        ls = latin_scale(self.name, bold, self.fonts_dir)
        body = "".join(
            f"{{\\fn{self.t['te'] if te else self.t['la']}\\fs{int(round(size if te else size * ls))}}}{_esc(seg)}"
            for te, seg in _runs(text)
        )
        tags = f"{{\\an{align}\\pos({int(x)},{int(y)})\\b{1 if bold else 0}\\c{_ass_color(color)}}}"
        return f"Dialogue: 1,0:00:00.00,0:00:05.00,Board,,0,0,0,,{tags}{body}"


def _box(x: float, y: float, w: float, h: float) -> list[int]:
    """Ink box for the writing animation, padded so the cover hides every
    glyph (Telugu vowel signs reach well below the line)."""
    x0, y0 = int(x - 8), int(y - 4)
    return [max(0, x0), max(0, y0), int(min(W - max(0, x0), w + 24)), int(min(H - max(0, y0), h + 12))]


def panel_box(lesson: dict) -> tuple[int, int, int, int]:
    return PANEL_TEACHER if lesson.get("teacher") in TEACHERS else PANEL_FULL


def item_visual(item: dict) -> tuple[str, str] | None:
    """('anim', spec) | ('picture', url) | None for a lesson item."""
    if item.get("anim"):
        return "anim", item["anim"]
    if item.get("picture_url"):
        return "picture", item["picture_url"]
    return None


def slide_visual_items(slide: dict) -> list[int]:
    return [i for i, it in enumerate(slide.get("items") or []) if item_visual(it)]


def _panel_png(lesson: dict, item: dict, final: bool, assets: dict | None) -> bytes | None:
    """The panel image on the board: first frame while its item is being
    spoken (the render animates over it), final frame afterwards."""
    from app.services.lesson_anim import anim_frame, picture_frame, png_bytes

    kind, ref = item_visual(item)
    _, _, w, h = panel_box(lesson)
    theme = lesson.get("theme") or DEFAULT_THEME
    if kind == "anim":
        return png_bytes(anim_frame(ref, w, h, 1.0 if final else 0.0, theme))
    data = (assets or {}).get(ref)
    if not data:
        return None
    return png_bytes(picture_frame(data, w, h, 1.08 if final else 1.0, theme))


def _layout(lesson: dict, slide_idx: int, reveal: int, fonts_dir: str | None, assets: dict | None = None):
    """Returns (ass_events, overlays[(png_bytes, x, y)], ink_boxes).

    ink_boxes are the [x, y, w, h] regions of what is NEW on this board
    (the newest item, or the title when nothing is revealed yet), in writing
    order — assemble.py uncovers them left-to-right to animate handwriting."""
    c = _Ctx(lesson.get("theme") or DEFAULT_THEME, fonts_dir)
    t = c.t
    slide = lesson["slides"][slide_idx]
    typ = slide["type"]
    events: list[str] = []
    overlays: list[tuple[bytes, int, int]] = []
    ink: list[list[int]] = []
    tb = t["title_bold"]
    teacher = lesson.get("teacher") in TEACHERS
    x1 = TEACHER_X1 if teacher else X1
    vis = slide_visual_items(slide) if typ not in ("title", "cta") else []
    if vis:
        x1 = panel_box(lesson)[0] - 40  # text column leaves room for the visual panel
    # Centered boards shift left of the teacher when one is standing there.
    cx, cw = ((X0 + TEACHER_X1) / 2, 1230) if teacher else (W / 2, 1500)

    if typ in ("title", "cta"):
        heading = slide["title"] or lesson["title"]
        sub = " · ".join(p for p in (lesson.get("class_name"), lesson.get("subject")) if p)
        size = 96
        lines = c.wrap(heading, size, cw, tb)[:3]
        y = H / 2 - len(lines) * line_height(size) / 2 - 40
        for ln in lines:
            events.append(c.event(cx, y, ln, size, t["title"], tb, align=8))
            w = c.width(ln, size, tb)
            ink.append(_box(cx - w / 2, y, w, line_height(size)))
            y += line_height(size)
        events.append(_rect(cx - 220, y + 18, 440, 6, t["rule"]))
        y += 50
        for it in (slide["items"] if typ == "cta" else []):
            if it.get("speaker") == "student":
                continue
            for ln in c.wrap(it["show"], 52, cw)[:2]:
                events.append(c.event(cx, y, ln, 52, t["text"], False, align=8))
                y += line_height(52)
        if sub and typ == "title":
            events.append(c.event(cx, y + 10, sub, 56, t["note"], False, align=8))
        return events, overlays, (ink if reveal == 0 else [])

    # Header
    title = slide["title"] or lesson["title"]
    y = TITLE_Y
    title_ink = []
    for ln in c.wrap(title, TITLE_SIZE, 1480, tb)[:2]:
        events.append(c.event(X0 - 20, y, ln, TITLE_SIZE, t["title"], tb))
        title_ink.append(_box(X0 - 20, y, c.width(ln, TITLE_SIZE, tb), line_height(TITLE_SIZE)))
        y += line_height(TITLE_SIZE)
    rule_y = max(int(y) + 14, 160)
    events.append(_rect(X0 - 20, rule_y, X1 - X0 + 40, 5, t["rule"]))
    body_y0 = rule_y + 40
    if reveal == 0:
        ink = title_ink

    # A student's line: shown in a speech bubble above the student, never
    # written on the board (the board keeps the teacher's items only).
    cur_item = slide["items"][reveal - 1] if 0 < reveal <= len(slide["items"]) else {}
    bubble_top = None
    if cur_item.get("speaker") == "student":
        bubble_top = _student_bubble(c, events, cur_item["show"], teacher)

    # Items 1..reveal, newest highlighted. Build blocks first, then keep the
    # newest ones that fit (older ones scroll off the top like a real board).
    blocks = []
    n_board = 0
    for j, it in enumerate(slide["items"][:reveal]):
        if it.get("speaker") == "student":
            continue
        n_board += 1
        current = j == reveal - 1
        if t.get("palette"):
            # Colourful board: each point keeps its own bright colour.
            color = t["palette"][(n_board - 1) % len(t["palette"])]
        else:
            color = t["current"] if current else (t["dim"] if typ == "steps" else t["text"])
        prefix = f"{n_board}." if typ == "steps" else ("•" if typ in ("points", "summary") else "")
        indent = 70 if prefix else 0
        avail = x1 - X0 - indent
        parts = []  # (kind, payload, dx, dy, w, h)
        h = 0.0
        if it["kind"] == "math" and it["show"]:
            pt = MATH_PT
            png = None
            try:
                png = _mathtext_png(it["show"], color, pt, t["math_font"])
                w_, h_ = _png_size(png)
                if w_ > avail:
                    pt = max(18, pt * avail / w_ * 0.98)
                    png = _mathtext_png(it["show"], color, pt, t["math_font"])
                    w_, h_ = _png_size(png)
            except Exception:
                png = None
            if png is not None:
                parts.append(("png", png, 0, 0, w_, h_))
                h = max(h_, line_height(TEXT_SIZE) * 0.8)
                if it["note"]:
                    nw = c.width(it["note"], NOTE_SIZE)
                    if w_ + 60 + nw <= avail:
                        parts.append(("note", it["note"], w_ + 60, max(0, (h_ - line_height(NOTE_SIZE)) / 2),
                                      nw, line_height(NOTE_SIZE)))
                    else:
                        for ln in c.wrap(it["note"], NOTE_SIZE, avail):
                            parts.append(("note", ln, 0, h + 6, c.width(ln, NOTE_SIZE), line_height(NOTE_SIZE)))
                            h += line_height(NOTE_SIZE)
            else:
                for ln in c.wrap(math_to_plain(it["show"]), TEXT_SIZE, avail):
                    parts.append(("text", ln, 0, h, c.width(ln, TEXT_SIZE), line_height(TEXT_SIZE)))
                    h += line_height(TEXT_SIZE)
        else:
            for ln in c.wrap(it["show"], TEXT_SIZE, avail):
                parts.append(("text", ln, 0, h, c.width(ln, TEXT_SIZE), line_height(TEXT_SIZE)))
                h += line_height(TEXT_SIZE)
            if it["note"]:
                for ln in c.wrap(it["note"], NOTE_SIZE, avail):
                    parts.append(("note", ln, 0, h + 4, c.width(ln, NOTE_SIZE), line_height(NOTE_SIZE)))
                    h += line_height(NOTE_SIZE)
        blocks.append({"prefix": prefix, "indent": indent, "parts": parts, "h": h, "color": color, "current": current})

    room = (bubble_top - 30 if bubble_top else BODY_Y1) - body_y0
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
            events.append(_rect(X0 - 34, y + 4, 8, max(40, b["h"] - 8), t["bar"]))
        if b["prefix"]:
            events.append(c.event(X0, y, b["prefix"], TEXT_SIZE, b["color"], True))
        for n, (kind, payload, dx, dy, pw, ph) in enumerate(b["parts"]):
            x = X0 + b["indent"] + dx
            if kind == "png":
                overlays.append((payload, int(x), int(y + dy)))
            elif kind == "text":
                events.append(c.event(x, y + dy, payload, TEXT_SIZE, b["color"]))
            else:
                events.append(c.event(x, y + dy, payload, NOTE_SIZE, t["note"]))
            if b["current"]:
                # The number/bullet is written together with the first line.
                bx = X0 if (n == 0 and b["prefix"]) else x
                ink.append(_box(bx, y + dy, (x - bx) + pw, ph))
        y += b["h"] + GAP
    # Visual panel: the newest visual among the revealed items.
    shown = [i for i in vis if i < reveal]
    if shown and bubble_top is None:
        i = shown[-1]
        try:
            pp = _panel_png(lesson, slide["items"][i], final=i != reveal - 1, assets=assets)
        except Exception:
            pp = None
        if pp:
            px, py, _, _ = panel_box(lesson)
            overlays.append((pp, px, py))
    return events, overlays, ink


def _round_rect(x: float, y: float, w: float, h: float, r: float, color: str, layer: int = 0) -> str:
    """ASS drawing: a rounded rectangle (with a little tail pointing down to the student)."""
    w, h, r = int(w), int(h), int(r)
    tx = int(STUDENT_CX - x)  # tail under the bubble, towards the student's head
    path = (f"m {r} 0 l {w - r} 0 b {w} 0 {w} 0 {w} {r} l {w} {h - r} b {w} {h} {w} {h} {w - r} {h} "
            f"l {tx + 34} {h} l {tx + 6} {h + 44} l {tx - 18} {h} "
            f"l {r} {h} b 0 {h} 0 {h} 0 {h - r} l 0 {r} b 0 0 0 0 {r} 0")
    return (f"Dialogue: {layer},0:00:00.00,0:00:05.00,Board,,0,0,0,,"
            f"{{\\an7\\pos({int(x)},{int(y)})\\bord0\\shad0\\c{_ass_color(color)}\\p1}}{path}{{\\p0}}")


def _student_bubble(c: "_Ctx", events: list[str], text: str, teacher: bool) -> int:
    """Speech bubble with the student's line above the student; returns its top y."""
    t = c.t
    x_max = (TEACHER_X1 if teacher else X1) - 10
    max_w = min(900, x_max - X0)
    pad = 30
    lines = c.wrap(text, BUBBLE_SIZE, max_w - 2 * pad)[:3]
    tw = max((c.width(ln, BUBBLE_SIZE) for ln in lines), default=200)
    bw = min(max_w, max(320, tw + 2 * pad))
    bh = len(lines) * line_height(BUBBLE_SIZE) + 2 * pad - 10
    bx = min(max(X0, STUDENT_CX - bw / 2), x_max - bw)
    by = STUDENT_TOP - 50 - bh
    events.append(_round_rect(bx - 5, by - 5, bw + 10, bh + 10, 34, t["bar"]))   # coloured rim
    events.append(_round_rect(bx, by, bw, bh, 30, "#FFFFFF"))
    y = by + pad - 6
    for ln in lines:
        events.append(c.event(bx + bw / 2, y, ln, BUBBLE_SIZE, "#1B2A41", True, align=8))
        y += line_height(BUBBLE_SIZE)
    return int(by - 5)


def _tighten(png: bytes, boxes: list[list[int]]) -> tuple[list[list[int]], str]:
    """Trim estimated ink boxes to the pixels actually drawn (text widths are
    estimates) and sample the exact board colour, so the writing cover is
    invisible and the pen stops where the ink ends."""
    import matplotlib.image as mpimg
    import numpy as np

    img = mpimg.imread(io.BytesIO(png), format="png")[..., :3]
    img = (img * 255).round().astype(np.int16) if img.dtype != np.uint8 else img.astype(np.int16)
    bg = img[3, 3]
    out = []
    for x, y, w, h in boxes:
        region = img[y:y + h, x:x + w]
        if region.size == 0:
            continue
        # Board colour right where this line is written (padded corner = board).
        bg = img[min(max(0, y), img.shape[0] - 1), min(max(0, x), img.shape[1] - 1)]
        ink = np.abs(region - bg).max(axis=2) > 24
        cols = np.where(ink.any(axis=0))[0]
        rows = np.where(ink.any(axis=1))[0]
        if not len(cols):
            continue
        x0, x1 = x + int(cols[0]) - 4, x + int(cols[-1]) + 6
        y0, y1 = y + int(rows[0]) - 4, y + int(rows[-1]) + 6
        x0, y0 = max(0, x0), max(0, y0)
        out.append([x0, y0, min(W, x1) - x0, min(H, y1) - y0, "{:02X}{:02X}{:02X}".format(*(int(v) for v in bg))])
    return out, "{:02X}{:02X}{:02X}".format(*(int(v) for v in img[3, 3]))


def render_slide(lesson: dict, slide_idx: int, reveal: int, fonts_dir: str | None = None,
                 assets: dict | None = None) -> tuple[bytes, list[list[int]]]:
    """Render one board state (slide `slide_idx`, items 1..`reveal`).
    Returns (png_bytes, ink_boxes) — ink boxes are only meaningful for
    animated themes (whiteboard handwriting)."""
    theme = lesson.get("theme") or DEFAULT_THEME
    events, overlays, ink = _layout(lesson, slide_idx, reveal, fonts_dir, assets)
    bg = THEMES[theme]["bg"]
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        ass = tdp / "slide.ass"
        ass.write_text(_ass_doc(events, shadow=theme in ("board", "colour")), encoding="utf-8")
        if THEMES[theme].get("decor"):
            bgp = tdp / "bg.png"
            bgp.write_bytes(_decor_bg(theme))
            inputs = ["-i", str(bgp)]
        else:
            inputs = ["-f", "lavfi", "-i", f"color=c=0x{bg.lstrip('#')}:s={W}x{H}:d=1"]
        for n, (png, _, _) in enumerate(overlays):
            p = tdp / f"m{n}.png"
            p.write_bytes(png)
            inputs += ["-i", str(p)]
        ass_path = ass.as_posix().replace(":", "\\:")
        fdir = Path(fonts_dir) if fonts_dir else FONTS_DIR
        fd = ":fontsdir='" + fdir.as_posix().replace(":", "\\:") + "'"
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
        png = out.read_bytes()
    if not THEMES[theme]["animate"] or not ink:
        return png, []
    boxes, _bg_hex = _tighten(png, ink)
    return png, boxes  # [x, y, w, h, board colour under this line]


@lru_cache(maxsize=4)
def _decor_bg(theme: str) -> bytes:
    """Colourful board background: flat navy writing area (so the handwriting
    cover matches exactly) framed by glowing corners, a rainbow top strip and
    faint science doodles at the edges."""
    from PIL import Image, ImageDraw, ImageFilter

    base = THEMES[theme]["bg"]
    img = Image.new("RGBA", (W, H), base)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    for (cx, cy, r, col) in ((-90, -90, 250, (30, 136, 229, 150)), (W, 0, 300, (236, 64, 122, 140)),
                             (0, H, 300, (255, 112, 67, 150)), (W, H, 220, (124, 77, 255, 120))):
        g.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(90)))
    d = ImageDraw.Draw(img)
    # Rainbow strip along the top and bottom edges.
    stops = [(255, 64, 129), (255, 167, 38), (255, 238, 88), (102, 187, 106), (41, 182, 246), (171, 71, 188)]
    for x in range(W):
        f = x / (W - 1) * (len(stops) - 1)
        i = min(int(f), len(stops) - 2)
        t_ = f - i
        c = tuple(int(stops[i][k] + (stops[i + 1][k] - stops[i][k]) * t_) for k in range(3))
        d.line([(x, 0), (x, 9)], fill=c)
        d.line([(x, H - 6), (x, H - 1)], fill=c)
    # Faint doodles in the right margin (outside the text area).
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d2 = ImageDraw.Draw(layer)
    doodle = (255, 255, 255, 60)
    for (cx, cy) in ((1856, 300), (1846, 560)):
        d2.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], outline=doodle, width=3)
        for dx, dy in ((-34, -28), (34, -22), (0, 38)):
            d2.line([(cx, cy), (cx + dx, cy + dy)], fill=doodle, width=3)
            d2.ellipse([cx + dx - 9, cy + dy - 9, cx + dx + 9, cy + dy + 9], outline=doodle, width=3)
    img.alpha_composite(layer)
    out = io.BytesIO()
    img.convert("RGB").save(out, "PNG")
    return out.getvalue()


def render_slide_png(lesson: dict, slide_idx: int, reveal: int, fonts_dir: str | None = None) -> bytes:
    return render_slide(lesson, slide_idx, reveal, fonts_dir)[0]


def theme_bg(lesson: dict) -> str:
    return THEMES[lesson.get("theme") or DEFAULT_THEME]["bg"].lstrip("#")
