"""Fact Shorts: one 45-60 s vertical YouTube Short per fact of a facts video.

Each Short is a fresh rewrite of one fact (Claude): a scroll-stopping hook in
the first seconds, the fact as a complete mini-story, and a last line pointing
to the full video. It reuses the fact's pictures (no new image cost), gets its
own narration in the video's narrator voice, and renders at 1080x1920:

    +-----------------+
    | DID YOU KNOW?   |  red pill + the fact headline (yellow, outlined)
    |  headline       |
    | +-------------+ |
    | |  picture    | |  1080x1080, slow continuous zoom per picture
    | |  [caption]  | |  the line's key words in a dark box
    | +-------------+ |
    |  (blurred pic)  |  bottom stays clear for the Shorts UI
    +-----------------+

Stored in lesson JSON "shorts" (a list, one entry per fact):
  {fact, headline, title, description, tags, lines:[{say, show, pic}],
   status: scripted|ready|failed, url, duration, error, pub_id, yt_url, publish_at}
"""
from __future__ import annotations

import io

SW, SH = 1080, 1920          # Short frame
PIC_Y = 430                  # top of the 1080x1080 picture square
PIC_SIZE = 1080
CAPTION_BOTTOM = PIC_Y + PIC_SIZE - 40
MIN_SECONDS, MAX_SECONDS = 45, 60

FULL_VIDEO_LINE = {
    "en": "▶ Watch the full video: {url}",
    "te": "▶ Full video ఇక్కడ చూడండి: {url}",
}
PILL = {"en": "DID YOU KNOW?", "te": "మీకు తెలుసా?"}


def lang_key(language: str | None) -> str:
    return "en" if (language or "").startswith("en") else "te"


def word_range(language: str | None, pace: float = 1.0) -> tuple[int, int]:
    """Spoken words for a 45-60 s Short (en ~140 wpm, Telugu-English ~105 wpm)."""
    wpm = (140 if lang_key(language) == "en" else 105) * max(0.7, min(1.3, pace or 1.0))
    return int(wpm * 46 / 60), int(wpm * 57 / 60)


# ------------------------------------------------------------------ data

def fact_slides(lesson: dict) -> list[tuple[int, int, dict]]:
    """[(fact number, slide index, slide)] in video order (countdown)."""
    out = []
    for si, sl in enumerate(lesson.get("slides") or []):
        title = (sl.get("title") or "").strip()
        if sl.get("type") == "points" and title.startswith("#"):
            digits = ""
            for ch in title[1:].lstrip():
                if not ch.isdigit():
                    break
                digits += ch
            if digits:
                out.append((int(digits), si, sl))
    return out


def headline(title: str) -> str:
    t = (title or "").strip().lstrip("#").lstrip("0123456789").strip()
    return t.lstrip(" ·:.-–—").strip()


def fact_pictures(lesson: dict, si: int) -> list[str]:
    """Pictures of one fact slide in order; falls back to the nearest picture."""
    from app.services.picture_scenes import scene_picture

    sl = lesson["slides"][si]
    pics = []
    for it in sl.get("items") or []:
        u = it.get("picture_url")
        if u and u not in pics:
            pics.append(u)
    if not pics:
        near = scene_picture(lesson, si, 1)
        if near:
            pics.append(near)
    return pics


def fact_digest(lesson: dict) -> list[dict]:
    """What Claude needs to rewrite each fact as a Short."""
    out = []
    for n, si, sl in fact_slides(lesson):
        prompts = [it.get("picture") or "" for it in sl.get("items") or [] if it.get("picture_url")]
        out.append({
            "fact": n,
            "headline": headline(sl.get("title") or ""),
            "story": " ".join((it.get("say") or "").strip() for it in sl.get("items") or []).strip(),
            "pictures": prompts or ["(one picture of this topic)"],
        })
    return out


def get_shorts(lesson: dict) -> list[dict]:
    return [s for s in (lesson.get("shorts") or []) if isinstance(s, dict) and isinstance(s.get("fact"), int)]


def find_short(lesson: dict, fact: int) -> dict | None:
    return next((s for s in get_shorts(lesson) if s["fact"] == fact), None)


def _clip(text, n: int) -> str:
    return " ".join(str(text or "").split())[:n]


def shorts_from_result(lesson: dict, specs: list[dict], keep: list[dict] | None = None) -> list[dict]:
    """Claude's specs -> stored Short entries (pictures resolved to URLs).
    Entries in `keep` (other facts, already made) stay as they are."""
    by_fact = {n: si for n, si, _ in fact_slides(lesson)}
    made = {}
    for sp in specs:
        n = sp.get("fact")
        if n not in by_fact:
            continue
        pics = fact_pictures(lesson, by_fact[n])
        lines = []
        for ln in sp.get("lines") or []:
            say = _clip(ln.get("say"), 600)
            if not say:
                continue
            k = int(ln.get("pic") or 0)
            pic = pics[k - 1] if pics and 1 <= k <= len(pics) else (pics[len(lines) % len(pics)] if pics else None)
            lines.append({"say": say, "show": _clip(ln.get("show"), 90).strip("$"), "pic": pic})
        if len(lines) < 2:
            continue
        title = _clip(sp.get("title"), 95)
        if "#shorts" not in title.lower():
            title = f"{title} #Shorts"[:100]
        made[n] = {
            "fact": n,
            "headline": headline(lesson["slides"][by_fact[n]].get("title") or ""),
            "title": title,
            "description": str(sp.get("description") or "").strip()[:1500],
            "tags": [_clip(t, 60) for t in (sp.get("tags") or []) if str(t).strip()][:15],
            "lines": lines,
            "status": "scripted",
        }
    out = [s for s in (keep or []) if s["fact"] not in made]
    out += made.values()
    order = [n for n, _, _ in fact_slides(lesson)]
    return sorted(out, key=lambda s: order.index(s["fact"]) if s["fact"] in order else 99)


def short_words(short: dict) -> int:
    return sum(len((ln.get("say") or "").split()) for ln in short.get("lines") or [])


def short_description(short: dict, language: str | None, full_url: str | None) -> str:
    desc = (short.get("description") or "").strip()
    if full_url:
        desc = FULL_VIDEO_LINE[lang_key(language)].format(url=full_url) + ("\n\n" + desc if desc else "")
    if "#shorts" not in desc.lower():
        desc = (desc + "\n\n#Shorts").strip()
    return desc[:4900]


def shorts_payload(lesson: dict) -> list[dict]:
    """Lightweight list for the editor (no narration text)."""
    return [{
        "fact": s["fact"], "headline": s.get("headline") or "", "title": s.get("title") or "",
        "description": s.get("description") or "", "status": s.get("status") or "scripted",
        "url": s.get("url"), "duration": s.get("duration"), "error": s.get("error"),
        "words": short_words(s), "lines": len(s.get("lines") or []),
        "pub_id": s.get("pub_id"), "yt_url": s.get("yt_url"), "publish_at": s.get("publish_at"),
    } for s in get_shorts(lesson)]


# --------------------------------------------------------------- drawing

def _cover(picture: bytes | None, size: tuple[int, int]):
    from PIL import Image, ImageDraw, ImageOps

    if picture:
        try:
            return ImageOps.fit(Image.open(io.BytesIO(picture)).convert("RGB"), size, Image.LANCZOS).convert("RGBA")
        except Exception:
            pass
    img = Image.new("RGBA", size)
    d = ImageDraw.Draw(img)
    for y in range(size[1]):
        t = y / size[1]
        d.line([(0, y), (size[0], y)], fill=(int(24 + 40 * t), int(20 + 12 * t), int(70 + 50 * t), 255))
    return img


def short_background_png(picture: bytes | None, head: str, language: str | None) -> bytes:
    """Full 1080x1920 background: blurred picture + red pill + the headline."""
    from PIL import ImageDraw, ImageEnhance, ImageFilter

    from app.services.facts_thumb import RED
    from app.services.lesson_thumb import _HEAVY, _font
    from app.services.picture_scenes import YELLOW, _latin, _line_sprite

    img = _cover(picture, (SW, SH))
    if picture:
        img = ImageEnhance.Brightness(img.filter(ImageFilter.GaussianBlur(28))).enhance(0.42)
    pill = PILL[lang_key(language)]
    d = ImageDraw.Draw(img)
    y = 120
    if _latin(pill):
        f = _font(_HEAVY, 52)
        tw = d.textlength(pill, font=f)
        asc, desc = f.getmetrics()
        x = (SW - tw) / 2 - 30
        d.rounded_rectangle([x, y, x + tw + 60, y + asc + desc + 22], radius=20, fill=RED + (255,),
                            outline=(255, 255, 255, 255), width=4)
        d.text((x + 30, y + 10), pill, font=f, fill="white")
        y += asc + desc + 50
    else:
        s = _line_sprite(pill, 52, (255, 255, 255), 0)
        if s is not None:
            x = (SW - s.width) // 2
            d.rounded_rectangle([x - 30, y, x + s.width + 30, y + s.height + 24], radius=20, fill=RED + (255,),
                                outline=(255, 255, 255, 255), width=4)
            img.alpha_composite(s, (x, y + 12))
            y += s.height + 52
    if head:
        # Yellow outlined headline, 1-2 lines, shrunk to fit the width.
        for ln in _split_lines(head):
            s = _line_sprite(ln.upper() if _latin(ln) else ln, _wrap_size(head), YELLOW, 6)
            if s is None:
                continue
            if s.width > SW - 80:
                k = (SW - 80) / s.width
                s = s.resize((int(s.width * k), int(s.height * k)))
            img.alpha_composite(s, ((SW - s.width) // 2, y))
            y += s.height + 6
    out = io.BytesIO()
    img.convert("RGB").save(out, "PNG")
    return out.getvalue()


def _wrap_size(head: str) -> int:
    n = len(head)
    return 82 if n <= 18 else 72 if n <= 30 else 62


def _split_lines(text: str) -> list[str]:
    from app.services.picture_scenes import _split

    return [text] if len(text) <= 18 else _split(text)


def short_caption_png(text: str) -> bytes:
    """Transparent 1080x1920 overlay: the line's key words near the picture's bottom."""
    from PIL import Image

    from app.services.picture_scenes import _card, _wrap

    img = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    text = (text or "").strip()
    if text:
        sprites, _ = _wrap(text, 70, SW - 150, 3)
        if sprites:
            gap = 8
            h = sum(s.height for s in sprites) + gap * (len(sprites) - 1)
            w = max(s.width for s in sprites)
            pad_x, pad_y = 36, 22
            y0 = CAPTION_BOTTOM - h - 2 * pad_y
            _card(img, ((SW - w) // 2 - pad_x, y0, (SW + w) // 2 + pad_x, CAPTION_BOTTOM), radius=24,
                  fill=(0, 0, 0, 190))
            y = y0 + pad_y
            for s in sprites:
                img.alpha_composite(s, ((SW - s.width) // 2, y))
                y += s.height + gap
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()
