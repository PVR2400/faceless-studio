"""Full-screen picture style ("pictures" theme) for facts videos.

Instead of a board, every scene shows a full-screen picture with a slow,
continuous Ken Burns move, and the spoken key words as a big caption on top —
the look of popular facts channels.

Per scene (one spoken item):
  - background: the picture of the item being spoken, else the last picture
    already shown on this fact, else the fact's first picture, else the
    nearest picture before it (the title uses the #1 fact's picture)
  - overlay (transparent PNG, kept still while the picture moves):
      fact slides — yellow "#N" badge + headline bar at the top, the item's
                    key words as a caption at the bottom
      title       — big title + "N FACTS" badge
      recap       — the recap list in a dark card
      cta         — "Like • Share • Subscribe" + channel name
  - an item with a built-in animation shows it big in the middle over a
    blurred, darkened copy of the picture (caption baked in, no camera move)

The renderer zooms consecutive scenes on the same picture as ONE continuous
move (render_job assigns each its slice), alternating zoom in / zoom out per
picture, so cuts between sentences don't jump.
"""
from __future__ import annotations

import io

W, H = 1920, 1080
YELLOW = (255, 214, 0)
INK = (8, 8, 12)
PICTURE_STYLE_CINEMATIC = (
    "vivid cinematic digital illustration, dramatic lighting, rich saturated colours, highly detailed, "
    "wide 16:9 composition with the subject clearly visible, no text, no letters, no words, no watermark: "
)
ANIM_BOX = (330, 150, 1260, 700)  # x, y, w, h of a built-in animation over the picture


def _fact_slides(lesson: dict) -> list[int]:
    return [i for i, s in enumerate(lesson.get("slides") or [])
            if s.get("type") == "points" and (s.get("title") or "").lstrip().startswith("#")]


def _pics(slide: dict) -> list[tuple[int, str]]:
    return [(ii, it["picture_url"]) for ii, it in enumerate(slide.get("items") or []) if it.get("picture_url")]


def scene_picture(lesson: dict, si: int, reveal: int) -> str | None:
    """Picture URL shown behind scene (slide si, items 1..reveal visible)."""
    slides = lesson.get("slides") or []
    if not (0 <= si < len(slides)):
        return None
    sl = slides[si]
    if sl.get("type") == "title":
        facts = _fact_slides(lesson)
        for fi in reversed(facts):  # #1 (the most shocking) first, like the thumbnail
            if _pics(slides[fi]):
                return _pics(slides[fi])[0][1]
    pics = _pics(sl)
    if pics:
        shown = [u for ii, u in pics if ii < max(1, reveal)]
        return shown[-1] if shown else pics[0][1]
    if sl.get("type") == "summary":
        facts = _fact_slides(lesson)
        k = max(0, reveal - 1)
        with_pics = [fi for fi in reversed(facts) if _pics(slides[fi])]
        if with_pics:
            return _pics(slides[with_pics[k % len(with_pics)]])[0][1]
    for j in range(si - 1, -1, -1):  # nearest earlier picture
        if _pics(slides[j]):
            return _pics(slides[j])[-1][1]
    for j in range(si + 1, len(slides)):
        if _pics(slides[j]):
            return _pics(slides[j])[0][1]
    return None


# ---------------------------------------------------------------- drawing

def _latin(text: str) -> bool:
    from app.services.lesson_thumb import is_latin

    return is_latin(text)


def _line_sprite(text: str, size: int, fill=(255, 255, 255), stroke: int = 0, heavy: bool = True):
    from app.services.facts_thumb import _text_sprite
    from app.services.lesson_thumb import _BOLD, _font

    if heavy or not _latin(text):
        return _text_sprite(text, size, fill, stroke)
    from PIL import Image, ImageDraw

    f = _font(_BOLD, size)
    tmp = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    l, t, r, b = tmp.textbbox((0, 0), text, font=f, stroke_width=stroke)
    img = Image.new("RGBA", (r - l + 4, b - t + 4), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((2 - l, 2 - t), text, font=f, fill=fill, stroke_width=stroke, stroke_fill=INK)
    return img


def _wrap(text: str, size: int, max_w: int, max_lines: int, heavy: bool = True) -> tuple[list, int]:
    """Greedy word wrap into sprites; shrinks the font until it fits."""
    words = text.split()
    for sz in range(size, 26, -4):
        lines, cur = [], ""
        ok = True
        for w in words:
            trial = f"{cur} {w}".strip()
            spr = _line_sprite(trial, sz, heavy=heavy)
            if spr is not None and spr.width > max_w and cur:
                lines.append(cur)
                cur = w
            else:
                cur = trial
        if cur:
            lines.append(cur)
        sprites = [_line_sprite(ln, sz, heavy=heavy) for ln in lines]
        if any(s is None for s in sprites):
            return [], sz
        if len(lines) > max_lines or any(s.width > max_w for s in sprites):
            ok = False
        if ok:
            return sprites, sz
    sprites = [s for s in (_line_sprite(ln, 28, heavy=heavy) for ln in lines[:max_lines]) if s is not None]
    return sprites, 28


def _card(img, box, radius=28, fill=(0, 0, 0, 170)):
    from PIL import Image, ImageDraw

    x0, y0, x1, y1 = box
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill)
    img.alpha_composite(layer)


def _caption(img, text: str, bottom: int = H - 70):
    """Big key-words caption in a dark rounded box near the bottom."""
    sprites, _ = _wrap(text, 76, W - 260, 2)
    if not sprites:
        return
    gap = 10
    h = sum(s.height for s in sprites) + gap * (len(sprites) - 1)
    w = max(s.width for s in sprites)
    pad_x, pad_y = 44, 26
    y0 = bottom - h - 2 * pad_y
    _card(img, ((W - w) // 2 - pad_x, y0, (W + w) // 2 + pad_x, bottom), fill=(0, 0, 0, 175))
    y = y0 + pad_y
    for s in sprites:
        img.alpha_composite(s, ((W - s.width) // 2, y))
        y += s.height + gap


def _fact_header(img, title: str):
    """Yellow '#N' badge + the fact headline in a bar at the top-left."""
    from PIL import ImageDraw

    from app.services.lesson_thumb import _HEAVY, _font

    num, head = "", title
    t = title.strip()
    if t.startswith("#"):
        rest = t[1:].lstrip()
        digits = ""
        while rest and rest[0].isdigit():
            digits += rest[0]
            rest = rest[1:]
        num = digits
        head = rest.lstrip(" ·:.-–—").strip()
    x = 48
    if num:
        d = ImageDraw.Draw(img)
        r = 74
        d.ellipse([x, 40, x + 2 * r, 40 + 2 * r], fill=YELLOW + (255,), outline=INK + (255,), width=6)
        f = _font(_HEAVY, 84 if len(num) < 2 else 70)
        label = f"#{num}"
        tw = d.textlength(label, font=f)
        asc, desc = f.getmetrics()
        d.text((x + r - tw / 2, 40 + r - (asc + desc) / 2 + 4), label, font=f, fill=INK)
        x += 2 * r + 22
    if head:
        sprites, _ = _wrap(head, 56, W - x - 80, 1)
        if sprites:
            s = sprites[0]
            y = 40 + 74 - s.height // 2 if num else 50
            _card(img, (x - 20, y - 18, x + s.width + 26, y + s.height + 18), radius=22, fill=(0, 0, 0, 160))
            img.alpha_composite(s, (x, y))


def _center_title(img, title: str, n_facts: int):
    from PIL import ImageDraw

    from app.services.facts_thumb import RED
    from app.services.lesson_thumb import _HEAVY, _font

    sprites = []
    for i, ln in enumerate(_split(title)):
        s = _line_sprite(ln.upper() if _latin(ln) else ln, 130, YELLOW if i == 0 else (255, 255, 255), 9)
        if s is not None:
            k = min(1.0, (W - 200) / s.width)
            if k < 1:
                s = s.resize((int(s.width * k), int(s.height * k)))
            sprites.append(s)
    h = sum(s.height for s in sprites) + 14 * max(0, len(sprites) - 1)
    y = (H - h) // 2 + (40 if n_facts else 0)
    if n_facts:
        d = ImageDraw.Draw(img)
        f = _font(_HEAVY, 64)
        label = f"{n_facts} FACTS"
        tw = d.textlength(label, font=f)
        asc, desc = f.getmetrics()
        bx = (W - tw) / 2 - 34
        by = y - asc - desc - 70
        d.rounded_rectangle([bx, by, bx + tw + 68, by + asc + desc + 24], radius=18, fill=RED + (255,),
                            outline=(255, 255, 255, 255), width=5)
        d.text((bx + 34, by + 10), label, font=f, fill="white")
    for s in sprites:
        img.alpha_composite(s, ((W - s.width) // 2, y))
        y += s.height + 14


def _split(text: str) -> list[str]:
    words = text.split()
    if len(words) <= 3:
        return [text]
    best, cut = None, 1
    for i in range(1, len(words)):
        d = abs(len(" ".join(words[:i])) - len(" ".join(words[i:])))
        if best is None or d < best:
            best, cut = d, i
    return [" ".join(words[:cut]), " ".join(words[cut:])]


def _recap(img, slide: dict, reveal: int):
    items = [it for it in slide.get("items") or [] if it.get("speaker") != "student"][: max(0, reveal)]
    head = _line_sprite(slide.get("title") or "Quick recap", 74, YELLOW, 6)
    rows = []
    for it in items:
        sp, _ = _wrap("• " + (it.get("show") or ""), 54, W - 520, 2, heavy=False)
        rows.append(sp)
    h = (head.height if head else 0) + 30 + sum(sum(s.height for s in r) + 18 for r in rows)
    x0, x1 = 200, W - 200
    y0 = max(60, (H - h) // 2 - 40)
    _card(img, (x0, y0, x1, y0 + h + 80), fill=(0, 0, 0, 185))
    y = y0 + 40
    if head:
        img.alpha_composite(head, ((W - head.width) // 2, y))
        y += head.height + 30
    for r in rows:
        for s in r:
            img.alpha_composite(s, (x0 + 70, y))
            y += s.height
        y += 18


def _cta(img, slide: dict, channel_name: str):
    _center_title(img, slide.get("title") or "Like • Share • Subscribe", 0)
    if channel_name:
        s = _line_sprite(channel_name, 60, (255, 255, 255), 5)
        if s is not None:
            img.alpha_composite(s, ((W - s.width) // 2, H - 220))


def overlay_png(lesson: dict, si: int, reveal: int, channel_name: str = "") -> bytes:
    """Transparent 1920x1080 overlay (captions/badges) for one scene."""
    from PIL import Image

    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_overlay(img, lesson, si, reveal, channel_name)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def draw_overlay(img, lesson: dict, si: int, reveal: int, channel_name: str = "") -> None:
    slides = lesson.get("slides") or []
    sl = slides[si]
    typ = sl.get("type")
    items = sl.get("items") or []
    current = items[reveal - 1] if 0 < reveal <= len(items) else None
    if typ == "title":
        n = lesson.get("facts_count") or len(_fact_slides(lesson))
        _center_title(img, sl.get("title") or lesson.get("title") or "", int(n or 0))
    elif typ == "summary":
        _recap(img, sl, reveal)
    elif typ == "cta":
        _cta(img, sl, channel_name)
    else:
        _fact_header(img, sl.get("title") or "")
        text = (current or {}).get("show") or ("" if current else "")
        if text and not (current or {}).get("quiz"):  # the quiz card shows the question
            _caption(img, text.strip("$"))


def picture_base(picture: bytes | None) -> "object":
    """RGBA 1920x1080 picture (cover-fit), or a dark gradient without one."""
    from PIL import Image, ImageDraw, ImageOps

    if picture:
        try:
            pic = Image.open(io.BytesIO(picture)).convert("RGB")
            return ImageOps.fit(pic, (W, H), Image.LANCZOS).convert("RGBA")
        except Exception:
            pass
    img = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(20 + 30 * t), int(24 + 10 * t), int(70 + 40 * t), 255))
    return img


def still_scene_png(lesson: dict, si: int, reveal: int, picture: bytes | None, channel_name: str = "",
                    for_anim: bool = False) -> bytes:
    """A complete still frame: picture (blurred + darkened behind an animation) + overlay."""
    from PIL import Image, ImageEnhance, ImageFilter

    img = picture_base(picture)
    if for_anim:
        img = img.filter(ImageFilter.GaussianBlur(18))
        img = ImageEnhance.Brightness(img).enhance(0.45)
    draw_overlay(img, lesson, si, reveal, channel_name)
    out = io.BytesIO()
    img.convert("RGB").save(out, "PNG")
    return out.getvalue()


def ken_burns_slices(groups: list[tuple[str | None, float]], amount: float = 0.16) -> list[tuple[float, float] | None]:
    """Zoom ranges for consecutive scenes: [(picture key, seconds)] ->
    [(z_start, z_end)] so scenes sharing a picture zoom as one continuous
    move; zoom in on one picture, out on the next. None for scenes with no key."""
    out: list[tuple[float, float] | None] = [None] * len(groups)
    i, n_group = 0, 0
    while i < len(groups):
        key = groups[i][0]
        if key is None:
            i += 1
            continue
        j = i
        while j < len(groups) and groups[j][0] == key:
            j += 1
        total = sum(max(0.01, d) for _, d in groups[i:j])
        t = 0.0
        zin = n_group % 2 == 0
        for k in range(i, j):
            a, b = t / total, (t + max(0.01, groups[k][1])) / total
            za, zb = (1 + amount * a, 1 + amount * b) if zin else (1 + amount * (1 - a), 1 + amount * (1 - b))
            out[k] = (round(za, 4), round(zb, 4))
            t += max(0.01, groups[k][1])
        n_group += 1
        i = j
    return out
