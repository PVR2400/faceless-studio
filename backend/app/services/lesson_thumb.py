"""Exam-style thumbnails for lesson videos (no AI image, free, instant).

Layout (1280x720):
  - blue gradient board with a faint grid
  - top-left pills: "CLASS 10 · CBSE" (red) + subject (yellow)
  - huge chapter title (white, heavy, 1-2 lines, auto-fit)
  - yellow tag banner with the sub-topic ("HCF & LCM")
  - a white board card with the lesson's first formula
  - the lesson's teacher (madam / sir) on the right
  - bottom line: "Step by step · Free PDF notes" + channel name

Text is Latin only (English lessons): Pillow can't shape Telugu, so Telugu
lessons keep the old title-over-visual thumbnail.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

W, H = 1280, 720

_HEAVY = ["NotoSans-Black.ttf", "NotoSans-ExtraBold.ttf", "ariblk.ttf", "NotoSans-Bold.ttf", "arialbd.ttf"]
_BOLD = ["NotoSans-Bold.ttf", "arialbd.ttf"]
_FONT_DIRS = ["/usr/share/fonts/truetype/noto", "/usr/share/fonts/opentype/noto", "C:/Windows/Fonts"]

SUBJECT_SHORT = {
    "mathematics": "MATHS", "maths": "MATHS", "science": "SCIENCE", "social science": "SOCIAL",
    "social studies": "SOCIAL", "english": "ENGLISH", "physical science": "PHYSICS",
    "physics": "PHYSICS", "chemistry": "CHEMISTRY", "biology": "BIOLOGY",
}
SYLLABUS_SHORT = {"cbse": "CBSE", "ap_ts": "SSC"}


def _font_file(names: list[str]) -> str:
    for d in _FONT_DIRS:
        for n in names:
            p = Path(d) / n
            if p.exists():
                return str(p)
    import matplotlib

    return str(Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans-Bold.ttf")


def _font(names: list[str], size: int):
    from PIL import ImageFont

    return ImageFont.truetype(_font_file(names), size)


def is_latin(text: str) -> bool:
    """Latin letters + punctuation/symbols only (Pillow can't shape Indic scripts)."""
    return all(ord(ch) < 0x0250 or 0x2000 <= ord(ch) <= 0x2BFF for ch in text if not ch.isspace())


def default_thumb_text(lesson: dict, topic: str, title: str = "") -> dict:
    """Big title (chapter) + tag (sub-topic) from the video topic / lesson title."""
    topic = (topic or "").strip()
    big, tag = "", ""
    m = re.match(r"^(?:Chapter\s*\d+\s*:\s*)?(.+?)\s*\((?:CBSE/NCERT\s*)?[^)]*\)\s*(?:—\s*(.+))?$", topic)
    if m:
        big = m.group(1).strip()
        tag = (m.group(2) or "").strip()
    else:
        parts = re.split(r"\s+[—–-]\s+", topic, maxsplit=1)
        big = parts[0].strip()
        tag = parts[1].strip() if len(parts) > 1 else ""
    if not big:
        big = (lesson.get("title") or title or "Lesson").strip()
    # Tags read best at a few words.
    tag = re.sub(r"^(only|just)\s+", "", tag, flags=re.I)
    words = tag.split()
    if len(words) > 5:
        # "HCF and LCM by prime factorisation" -> "HCF and LCM"
        cut = re.split(r"\s+(?:by|using|with|for|—|-)\s+", tag, maxsplit=1)[0].split()
        tag = " ".join(cut if 2 <= len(cut) <= 5 else words[:5])
    return {"title": big[:60], "tag": tag[:48]}


def _first_math(lesson: dict) -> str | None:
    for s in lesson.get("slides") or []:
        for it in s.get("items") or []:
            if it.get("kind") == "math" and it.get("show"):
                tex = it["show"].strip("$")
                if 4 <= len(tex) <= 40:
                    return tex
    return None


def _fit_lines(draw, text: str, names: list[str], max_w: int, sizes: range, max_lines: int = 2):
    """Largest font size where `text` wraps into <= max_lines lines of max_w px."""
    words = text.split()
    for size in sizes:
        f = _font(names, size)
        lines, cur = [], ""
        for w in words:
            trial = f"{cur} {w}".strip()
            if cur and draw.textlength(trial, font=f) > max_w:
                lines.append(cur)
                cur = w
            else:
                cur = trial
        if cur:
            lines.append(cur)
        if len(lines) <= max_lines and all(draw.textlength(ln, font=f) <= max_w for ln in lines):
            return f, lines, size
    f = _font(names, sizes[-1])
    return f, [text], sizes[-1]


def _pill(draw, x, y, text, font, fill, color, pad_x=22, pad_y=10) -> int:
    tw = draw.textlength(text, font=font)
    asc, desc = font.getmetrics()
    h = asc + desc + 2 * pad_y
    draw.rounded_rectangle([x, y, x + tw + 2 * pad_x, y + h], radius=h // 2, fill=fill)
    draw.text((x + pad_x, y + pad_y), text, font=font, fill=color)
    return int(x + tw + 2 * pad_x)


def build_lesson_thumbnail(lesson: dict, big: str, tag: str, channel_name: str = "",
                           class_name: str = "", subject: str = "", syllabus: str = "") -> bytes:
    """JPEG bytes (1280x720)."""
    from PIL import Image, ImageDraw, ImageFilter

    img = Image.new("RGB", (W, H), "#0B2A66")
    draw = ImageDraw.Draw(img)
    # Vertical blue gradient + faint grid (board feel).
    for y in range(H):
        t = y / H
        r, g, b = int(11 + 10 * t), int(42 + 40 * t), int(102 + 90 * t)
        draw.line([(0, y), (W, y)], fill=(r, g, b))
    grid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    for x in range(0, W, 48):
        gd.line([(x, 0), (x, H)], fill=(255, 255, 255, 18))
    for y in range(0, H, 48):
        gd.line([(0, y), (W, y)], fill=(255, 255, 255, 18))
    img = Image.alpha_composite(img.convert("RGBA"), grid)
    draw = ImageDraw.Draw(img)

    teacher = lesson.get("teacher") if lesson.get("teacher") in ("female", "male") else None
    text_w = 760 if teacher else 1160

    # Formula card behind the teacher (right side), slightly tilted.
    tex = _first_math(lesson)
    if tex:
        try:
            from app.services.lesson_slides import _mathtext_png

            png = _mathtext_png(f"${tex}$", "#0D2B6B", 40, None, dpi=110)
            m = Image.open(io.BytesIO(png)).convert("RGBA")
            cw, ch = max(m.width + 60, 360), m.height + 50
            card = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
            cd = ImageDraw.Draw(card)
            cd.rounded_rectangle([0, 0, cw - 1, ch - 1], radius=22, fill=(255, 255, 255, 240))
            card.alpha_composite(m, ((cw - m.width) // 2, (ch - m.height) // 2))
            card = card.rotate(4, expand=True, resample=Image.BICUBIC)
            cap = 420 if teacher else 520
            if card.width > cap:
                card = card.resize((cap, int(card.height * cap / card.width)), Image.LANCZOS)
            cx = W - card.width - 40
            cy = 26 if teacher else 470
            shadow = Image.new("RGBA", card.size, (0, 0, 0, 0))
            shadow.paste((0, 0, 0, 110), mask=card.split()[3])
            img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(8)), (cx + 8, cy + 10))
            img.alpha_composite(card, (cx, cy))
        except Exception:
            pass

    # Teacher on the right, big.
    if teacher:
        try:
            from app.render.teacher import draw_sprite

            sp = Image.open(io.BytesIO(draw_sprite(teacher, 1, True))).convert("RGBA")
            scale = 700 / sp.height
            sp = sp.resize((int(sp.width * scale), 700), Image.LANCZOS)
            img.alpha_composite(sp, (W - sp.width + 10, H - sp.height + 40))
        except Exception:
            pass

    draw = ImageDraw.Draw(img)
    # Pills: class · syllabus, subject.
    pf = _font(_BOLD, 34)
    cls = (class_name or "").upper().strip()
    syl = SYLLABUS_SHORT.get(syllabus or "", "")
    left = " · ".join(p for p in (cls, syl) if p)
    x = 48
    if left:
        x = _pill(draw, x, 40, left, pf, "#E53935", "white") + 14
    subj = SUBJECT_SHORT.get((subject or "").strip().lower(), (subject or "").upper()[:14])
    if subj:
        _pill(draw, x, 40, subj, pf, "#FFD54F", "#1A1A1A")

    # Big title.
    bf, lines, size = _fit_lines(draw, big.upper(), _HEAVY, text_w - 48, range(132, 60, -4))
    y = 150
    for ln in lines:
        draw.text((48, y), ln, font=bf, fill="white", stroke_width=max(4, size // 18), stroke_fill="#06163A")
        y += int(size * 1.08)

    # Tag banner.
    if tag:
        tf, tlines, tsize = _fit_lines(draw, tag.upper(), _HEAVY, text_w - 90, range(70, 34, -2), max_lines=1)
        tw = draw.textlength(tlines[0], font=tf)
        asc, desc = tf.getmetrics()
        bh = asc + desc + 24
        y += 18
        draw.rounded_rectangle([40, y, 40 + tw + 56, y + bh], radius=14, fill="#FFD54F")
        draw.text((68, y + 10), tlines[0], font=tf, fill="#111111")
        y += bh

    # Bottom line.
    sf = _font(_BOLD, 30)
    draw.text((48, H - 70), "Step by step  ·  Free PDF notes", font=sf, fill="#BBDEFB")
    if channel_name and is_latin(channel_name):
        cf = _font(_BOLD, 26)
        draw.text((48, H - 112), channel_name, font=cf, fill="#FFFFFF")

    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=90)
    return out.getvalue()


def thumb_text(lesson: dict, topic: str, title: str = "") -> dict:
    """Saved thumbnail text (Claude's suggestion or the user's edit), else derived."""
    if lesson.get("format") == "facts":
        from app.services.facts_thumb import facts_thumb_text

        return facts_thumb_text(lesson, title)
    t = lesson.get("thumb") if isinstance(lesson.get("thumb"), dict) else {}
    d = default_thumb_text(lesson, topic, title)
    return {"title": (t.get("title") or d["title"]).strip()[:60], "tag": (t.get("tag") if "tag" in t else d["tag"]).strip()[:48]}


def lesson_thumbnail_for(lesson: dict, topic: str, title: str, channel_name: str = "",
                         channel=None, storage=None, seed: int = 0) -> bytes | None:
    """Thumbnail for an English lesson; None when the text isn't Latin (Telugu).
    Facts videos get the creator's-face thumbnail (any language)."""
    if lesson.get("format") == "facts" and storage is not None:
        from app.services.facts_thumb import facts_thumbnail_for

        return facts_thumbnail_for(lesson, title, channel, storage, seed)
    t = thumb_text(lesson, topic, title)
    if not is_latin(t["title"] + t["tag"]):
        return None
    return build_lesson_thumbnail(
        lesson, t["title"], t["tag"], channel_name=channel_name,
        class_name=lesson.get("class_name") or "", subject=lesson.get("subject") or "",
        syllabus=lesson.get("syllabus") or "",
    )
