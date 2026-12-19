"""Facts-video thumbnails with the creator's own face (free, instant, Pillow).

Layout (1280x720), in the style of Indian facts channels:
  - background: the #1 fact's picture (the most shocking one), punchy colours,
    darkened on the text side — or a red sunburst when there is no picture
  - the creator's face on the right: a cut-out PNG (transparent background)
    gets a white sticker outline + shadow; a normal photo goes in a bold
    yellow ring
  - top-left badge "7 FACTS"
  - 2-4 huge words (yellow / white, thick black outline)
  - red tilted tag ("#1 IS SHOCKING")
Telugu text is shaped through libass (lesson_anim._indic_sprite) because
Pillow can't shape Indic scripts.

The creator's photos live on channels.host_faces as JSON:
  [{id, mood, key, url, cutout, label}]
"""
from __future__ import annotations

import io
import json
import random

W, H = 1280, 720
MOODS = ("shocked", "pointing", "smiling", "thinking")
MOOD_LABELS = {"shocked": "😱 Shocked", "pointing": "👉 Pointing", "smiling": "😄 Smiling", "thinking": "🤔 Thinking"}
FACE_EXT = {".png", ".jpg", ".jpeg", ".webp"}
MAX_FACE_BYTES = 15 * 1024 * 1024

YELLOW = (255, 235, 59)
RED = (229, 57, 53)
INK = (10, 10, 10)


# ---------------------------------------------------------------- photo library

def load_faces(raw) -> list[dict]:
    try:
        data = json.loads(raw) if isinstance(raw, str) else (raw or [])
    except Exception:
        return []
    out = []
    for f in data if isinstance(data, list) else []:
        if not isinstance(f, dict) or not isinstance(f.get("url"), str) or not f["url"]:
            continue
        out.append({
            "id": str(f.get("id") or ""),
            "mood": f.get("mood") if f.get("mood") in MOODS else "shocked",
            "key": str(f.get("key") or ""),
            "url": f["url"],
            "cutout": bool(f.get("cutout")),
            "label": str(f.get("label") or "").strip()[:80],
        })
    return out


def dump_faces(faces: list[dict]) -> str:
    return json.dumps(faces, ensure_ascii=False)


def pick_face(faces: list[dict], seed: int = 0) -> dict | None:
    """Shocked photos first (they get the most clicks), then pointing, then
    any; cut-outs before plain photos; varied between videos by seed."""
    if not faces:
        return None
    for mood in ("shocked", "pointing", None):
        pool = [f for f in faces if mood is None or f["mood"] == mood]
        if pool:
            cut = [f for f in pool if f["cutout"]]
            return random.Random(seed).choice(cut or pool)
    return None


def prepare_face(data: bytes) -> tuple[bytes, bool]:
    """Normalise an uploaded photo -> (PNG bytes, is_cutout). Rotated upright
    (EXIF), max 1400 px; a cut-out (transparent background) is trimmed to the
    person. Raises ValueError for files that aren't images."""
    from PIL import Image, ImageOps

    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception:
        raise ValueError("This file isn't a photo — use PNG or JPG")
    img = ImageOps.exif_transpose(img).convert("RGBA")
    alpha = img.getchannel("A")
    hist = alpha.histogram()
    transparent = sum(hist[:40]) / max(1, img.width * img.height)
    cutout = transparent >= 0.05
    if cutout:
        box = alpha.point(lambda v: 255 if v > 20 else 0).getbbox()
        if not box:
            raise ValueError("The photo is fully transparent")
        img = img.crop(box)
    else:
        img = img.convert("RGB").convert("RGBA")
    if max(img.size) > 1400:
        k = 1400 / max(img.size)
        img = img.resize((max(1, int(img.width * k)), max(1, int(img.height * k))), Image.LANCZOS)
    if min(img.size) < 120:
        raise ValueError("The photo is too small — use one at least 400 px tall")
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return out.getvalue(), cutout


# ---------------------------------------------------------------- drawing

def _latin(text: str) -> bool:
    from app.services.lesson_thumb import is_latin

    return is_latin(text)


def _outline(sprite, width: int, color=INK):
    """Sprite with a solid outline of `width` px around its alpha."""
    from PIL import Image, ImageFilter

    pad = width + 2
    a = Image.new("L", (sprite.width + 2 * pad, sprite.height + 2 * pad), 0)
    a.paste(sprite.getchannel("A"), (pad, pad))
    size = width * 2 + 1
    grown = a.filter(ImageFilter.MaxFilter(size if size % 2 else size + 1))
    out = Image.new("RGBA", a.size, color + (0,))
    out.putalpha(grown)
    out.alpha_composite(sprite, (pad, pad))
    return out


def _text_sprite(text: str, size: int, fill: tuple, stroke: int):
    """One line of text as a tight RGBA image with a black outline."""
    from PIL import Image, ImageDraw

    from app.services.lesson_thumb import _HEAVY, _font

    if not _latin(text):
        from app.services.lesson_anim import _indic_sprite

        spr = _indic_sprite(text, size, fill)
        return _outline(spr, stroke) if spr is not None else None
    f = _font(_HEAVY, size)
    tmp = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    l, t, r, b = tmp.textbbox((0, 0), text, font=f, stroke_width=stroke)
    img = Image.new("RGBA", (r - l + 4, b - t + 4), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((2 - l, 2 - t), text, font=f, fill=fill, stroke_width=stroke, stroke_fill=INK)
    return img


def _fit_sprite(spr, max_w: int, max_h: int):
    from PIL import Image

    k = min(1.0, max_w / spr.width, max_h / spr.height)
    if k < 1.0:
        spr = spr.resize((max(1, int(spr.width * k)), max(1, int(spr.height * k))), Image.LANCZOS)
    return spr


def _split_two(text: str) -> list[str]:
    words = text.split()
    if len(words) <= 1:
        return [text]
    best, cut = None, 1
    for i in range(1, len(words)):
        d = abs(len(" ".join(words[:i])) - len(" ".join(words[i:])))
        if best is None or d < best:
            best, cut = d, i
    return [" ".join(words[:cut]), " ".join(words[cut:])]


def _background(picture: bytes | None):
    from PIL import Image, ImageDraw, ImageEnhance, ImageOps

    if picture:
        try:
            pic = Image.open(io.BytesIO(picture)).convert("RGB")
            pic = ImageOps.fit(pic, (W, H), Image.LANCZOS, centering=(0.6, 0.45))
            pic = ImageEnhance.Color(pic).enhance(1.35)
            pic = ImageEnhance.Contrast(pic).enhance(1.12)
            img = pic.convert("RGBA")
            shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            sd = ImageDraw.Draw(shade)
            for x in range(W):  # dark on the left (text side), clear on the right
                t = max(0.0, 1 - x / (W * 0.62))
                sd.line([(x, 0), (x, H)], fill=(0, 0, 0, int(190 * t ** 1.3)))
            for y in range(H - 160, H):  # and a little at the bottom
                t = (y - (H - 160)) / 160
                sd.line([(0, y), (W, y)], fill=(0, 0, 0, int(110 * t)))
            img.alpha_composite(shade)
            return img
        except Exception:
            pass
    # No picture: red sunburst.
    img = Image.new("RGBA", (W, H), (120, 10, 10, 255))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(190 - 90 * t), int(25 - 15 * t), int(20 - 10 * t), 255))
    rays = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rays)
    cx, cy = int(W * 0.78), int(H * 0.5)
    import math

    for k in range(24):
        a0, a1 = (k * 2) * math.pi / 24, (k * 2 + 1) * math.pi / 24
        r = 1600
        rd.polygon([(cx, cy), (cx + r * math.cos(a0), cy + r * math.sin(a0)),
                    (cx + r * math.cos(a1), cy + r * math.sin(a1))], fill=(255, 200, 40, 38))
    img.alpha_composite(rays)
    return img


def _place_face(img, face: bytes, cutout: bool) -> int:
    """Draw the creator's face on the right; returns the x where it starts."""
    from PIL import Image, ImageDraw, ImageFilter, ImageOps

    ph = Image.open(io.BytesIO(face)).convert("RGBA")
    if cutout:
        k = min(690 / ph.height, 600 / ph.width)
        ph = ph.resize((max(1, int(ph.width * k)), max(1, int(ph.height * k))), Image.LANCZOS)
        sticker = _outline(ph, 12, (255, 255, 255))
        x = W - sticker.width + 10
        y = H - sticker.height + 18
        shadow = Image.new("RGBA", sticker.size, (0, 0, 0, 0))
        shadow.putalpha(sticker.getchannel("A").point(lambda v: int(v * 0.55)))
        img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14)), (x - 14, y + 10))
        img.alpha_composite(sticker, (x, y))
        return x
    # Plain photo: square crop (faces sit in the upper middle) in a bold ring.
    d = 460
    sq = ImageOps.fit(ph, (d, d), Image.LANCZOS, centering=(0.5, 0.35))
    mask = Image.new("L", (d, d), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, d - 1, d - 1], fill=255)
    ring = 18
    disc = Image.new("RGBA", (d + 2 * ring + 12, d + 2 * ring + 12), (0, 0, 0, 0))
    dd = ImageDraw.Draw(disc)
    dd.ellipse([0, 0, disc.width - 1, disc.height - 1], fill=INK + (255,))
    dd.ellipse([6, 6, disc.width - 7, disc.height - 7], fill=YELLOW + (255,))
    sq.putalpha(mask)
    disc.alpha_composite(sq, (ring + 6, ring + 6))
    x = W - disc.width - 34
    y = (H - disc.height) // 2 + 20
    shadow = Image.new("RGBA", disc.size, (0, 0, 0, 0))
    shadow.putalpha(disc.getchannel("A").point(lambda v: int(v * 0.5)))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14)), (x + 8, y + 12))
    img.alpha_composite(disc, (x, y))
    return x


def build_facts_thumbnail(big: str, tag: str, n_facts: int = 0, face: bytes | None = None,
                          cutout: bool = False, picture: bytes | None = None, channel_name: str = "") -> bytes:
    """JPEG bytes (1280x720)."""
    from PIL import Image, ImageDraw

    from app.services.lesson_thumb import _BOLD, _HEAVY, _font

    img = _background(picture)
    face_x = W
    if face:
        try:
            face_x = _place_face(img, face, cutout)
        except Exception:
            face_x = W
    text_w = max(560, min(W - 96, face_x - 70))
    d = ImageDraw.Draw(img)

    # Badge: "7 FACTS".
    y = 36
    if n_facts:
        bf = _font(_HEAVY, 54)
        label = f"{n_facts} FACTS"
        tw = d.textlength(label, font=bf)
        asc, desc = bf.getmetrics()
        d.rounded_rectangle([40, y, 40 + tw + 48, y + asc + desc + 20], radius=16, fill=RED + (255,),
                            outline=(255, 255, 255, 255), width=4)
        d.text((64, y + 8), label, font=bf, fill="white")
        y += asc + desc + 44
    else:
        y += 40

    # Big words: up to two lines, yellow then white.
    big = (big or "").strip()
    if big:
        text = big.upper() if _latin(big) else big
        lines = _split_two(text) if len(text) > 9 else [text]
        max_h = 190 if len(lines) == 1 else 165
        for i, ln in enumerate(lines):
            spr = _text_sprite(ln, 170, YELLOW if i == 0 else (255, 255, 255), 10)
            if spr is None:
                continue
            spr = _fit_sprite(spr, text_w, max_h)
            img.alpha_composite(spr, (40, y))
            y += spr.height + 4

    # Tag: red tilted banner.
    tag = (tag or "").strip()
    if tag:
        text = tag.upper() if _latin(tag) else tag
        spr = _text_sprite(text, 64, (255, 255, 255), 0)
        if spr is not None:
            spr = _fit_sprite(spr, text_w - 70, 80)
            pad_x, pad_y = 26, 14
            ban = Image.new("RGBA", (spr.width + 2 * pad_x, spr.height + 2 * pad_y), (0, 0, 0, 0))
            bd = ImageDraw.Draw(ban)
            bd.rounded_rectangle([0, 0, ban.width - 1, ban.height - 1], radius=14, fill=RED + (255,),
                                 outline=INK + (255,), width=5)
            ban.alpha_composite(spr, (pad_x, pad_y))
            ban = ban.rotate(3, expand=True, resample=Image.BICUBIC)
            img.alpha_composite(ban, (34, min(y + 22, H - ban.height - 60)))

    if channel_name and _latin(channel_name):
        cf = _font(_BOLD, 28)
        d = ImageDraw.Draw(img)
        d.text((44, H - 58), channel_name, font=cf, fill="white", stroke_width=3, stroke_fill=INK)

    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=90)
    return out.getvalue()


# ---------------------------------------------------------------- from a video

def shock_picture_url(lesson: dict) -> str | None:
    """The #1 fact's picture (the last fact slide), else the nearest fact
    picture before it, else any picture in the video."""
    slides = lesson.get("slides") or []
    facts = [s for s in slides if s.get("type") == "points" and (s.get("title") or "").lstrip().startswith("#")]
    for s in list(reversed(facts)) + list(reversed(slides)):
        for it in s.get("items") or []:
            if it.get("picture_url"):
                return it["picture_url"]
    return None


def facts_thumb_text(lesson: dict, title: str = "") -> dict:
    t = lesson.get("thumb") if isinstance(lesson.get("thumb"), dict) else {}
    big = (t.get("title") or "").strip()
    if not big:
        words = (lesson.get("title") or title or "Amazing Facts").split()
        big = " ".join(words[:4])
    tag = (t.get("tag") if "tag" in t else "#1 is shocking") or ""
    return {"title": big[:60], "tag": tag.strip()[:48]}


def facts_thumbnail_for(lesson: dict, title: str, channel, storage, seed: int = 0) -> bytes:
    """Thumbnail for a facts video: the channel's face photo + the #1 fact's picture."""

    def _read(url: str) -> bytes | None:
        try:
            key = url.split("/files/", 1)[-1] if "/files/" in url else url.lstrip("/")
            return storage.read_bytes(key)
        except Exception:
            return None

    face = pick_face(load_faces(getattr(channel, "host_faces", None)), seed) if channel is not None else None
    face_bytes = _read(face["url"]) if face else None
    pic_url = shock_picture_url(lesson)
    t = facts_thumb_text(lesson, title)
    n = lesson.get("facts_count") or sum(
        1 for s in lesson.get("slides") or [] if (s.get("title") or "").lstrip().startswith("#"))
    return build_facts_thumbnail(
        t["title"], t["tag"], int(n or 0), face=face_bytes, cutout=bool(face and face["cutout"]),
        picture=_read(pic_url) if pic_url else None,
        channel_name=getattr(channel, "name", "") or "",
    )
