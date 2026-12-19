"""Built-in 2D science / maths animations and picture panels for lesson boards.

A lesson item may carry
  - anim:    "name: arg | arg | arg" from the library below, or
  - picture: a short real-life example to illustrate (free AI image).

The board reserves a panel beside the text (left of the teacher). While the
item is spoken the panel plays the animation (or slowly zooms the picture);
afterwards the final frame stays on the board.

Everything is drawn with Pillow — free, exact and fast. Telugu / Hindi (any
Indic) labels are shaped by libass (ffmpeg's ass filter) once per label and
pasted as a sprite, because Pillow here has no complex-text shaping.
"""
from __future__ import annotations

import functools
import io
import math
import random
import subprocess
import tempfile
from pathlib import Path

ANIM_SECONDS = 3.6        # animation length; the last frame then holds
ZOOM_SECONDS = 5.0        # picture slow-zoom length
FPS = 30

# name -> (args help, description) — also shown to Claude in the lesson prompt.
LIBRARY: dict[str, tuple[str, str]] = {
    "molecules": ("A | B | product", "two molecules move together and combine into a product"),
    "balance": ("left side | right side", "a balance scale tips, then levels: equal on both sides"),
    "bubbles": ("what reacts | gas given off", "beaker with fizzing gas bubbles rising"),
    "colour": ("from colour | to colour | label", "liquid in a beaker changes colour (indicator, reaction)"),
    "heat": ("what is heated | what comes out", "beaker on a flame, heat waves and steam"),
    "circuit": ("label", "battery, wires, moving current and a bulb lighting up"),
    "light": ("reflect or refract", "a light ray hits a mirror (reflect) or a glass block (refract)"),
    "factor_tree": ("number", "a prime factor tree grows down from the number"),
    # History / geography
    "timeline": ("event | event | event (2-5, e.g. 1526 Babur)", "dates/events appear one by one along a timeline"),
    "river": ("source | river name | where it ends", "a river flows from its mountain source down to the sea"),
    "route": ("from | to | label", "a path is drawn between two places with a moving marker (journey, trade route, invasion)"),
    # Biology / nature / any process
    "cycle": ("stage | stage | stage (3-5)", "stages appear around a circle with arrows (water cycle, life cycle, food chain)"),
    "growth": ("start | end", "a seed sprouts and grows into a plant under the sun (growth, nature, seasons)"),
    "orbit": ("centre | moving body | label", "a body revolves around the centre (Earth and Sun, Moon, electrons)"),
    # Maths
    "number_line": ("start | jump (e.g. -3 | +5)", "hops along a number line from start by the jump"),
    "fraction": ("a/b | label", "a circle split into b parts fills a of them"),
}

COLOURS = {
    "red": (229, 57, 53), "pink": (240, 98, 146), "orange": (255, 152, 0), "yellow": (255, 235, 59),
    "green": (67, 160, 71), "blue": (30, 136, 229), "purple": (142, 36, 170), "violet": (126, 87, 194),
    "colourless": (220, 235, 245), "colorless": (220, 235, 245), "white": (240, 240, 240),
    "brown": (141, 110, 99), "black": (40, 40, 40), "grey": (158, 158, 158), "gray": (158, 158, 158),
    # Telugu
    "ఎరుపు": (229, 57, 53), "నీలం": (30, 136, 229), "ఆకుపచ్చ": (67, 160, 71), "పసుపు": (255, 235, 59),
    "గులాబీ": (240, 98, 146), "ఊదా": (142, 36, 170), "నారింజ": (255, 152, 0), "తెలుపు": (240, 240, 240),
    "నలుపు": (40, 40, 40), "గోధుమ": (141, 110, 99), "రంగులేని": (220, 235, 245),
    # Hindi
    "लाल": (229, 57, 53), "नीला": (30, 136, 229), "हरा": (67, 160, 71), "पीला": (255, 235, 59),
    "गुलाबी": (240, 98, 146), "बैंगनी": (142, 36, 170), "नारंगी": (255, 152, 0), "सफ़ेद": (240, 240, 240),
    "सफेद": (240, 240, 240), "काला": (40, 40, 40), "भूरा": (141, 110, 99), "रंगहीन": (220, 235, 245),
}

# Panel colours per board theme: (panel fill, frame, text, accent)
PANEL_STYLE = {
    "colour": ((22, 38, 84), (79, 195, 247), (236, 244, 255), (255, 213, 79)),
    "whiteboard": ((255, 255, 255), (21, 101, 192), (30, 30, 30), (229, 57, 53)),
    "board": ((23, 54, 40), (255, 213, 79), (242, 242, 236), (255, 213, 79)),
}


def parse_anim(spec: str | None) -> tuple[str, list[str]] | None:
    """'molecules: H2 | O2 | H2O' -> ('molecules', ['H2', 'O2', 'H2O']); None if unknown."""
    if not spec or not isinstance(spec, str):
        return None
    name, _, rest = spec.partition(":")
    name = name.strip().lower().replace(" ", "_").replace("-", "_")
    name = {"color": "colour", "numberline": "number_line", "factortree": "factor_tree", "map": "route"}.get(name, name)
    if name not in LIBRARY:
        return None
    args = [a.strip()[:28] for a in rest.split("|")] if rest.strip() else []
    return name, args


def _latin(text: str) -> bool:
    return all(ord(ch) < 0x0250 or 0x2000 <= ord(ch) <= 0x2BFF for ch in text if not ch.isspace())


def library_prompt() -> str:
    return "\n".join(f'  - "{n}: {a}" — {d}' for n, (a, d) in LIBRARY.items())


# ---------------------------------------------------------------- drawing helpers

def _font(size: int):
    from app.services.lesson_thumb import _BOLD, _font as f

    return f(_BOLD, size)


def _ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


@functools.lru_cache(maxsize=256)
def _indic_sprite(text: str, size: int, fill: tuple):
    """Shaped Indic text as a tight RGBA PIL image (None if libass is unavailable)."""
    from PIL import Image

    from app.render.assemble import _script_font

    fonts = Path(__file__).resolve().parent.parent / "assets" / "fonts"
    pad = size
    cw = max(64, int(len(text) * size * 0.9) + 2 * pad)
    cw += cw % 2
    ch = int(size * 2.6) + 2 * pad
    ch += ch % 2
    safe = text.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")
    ass = "\n".join([
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {cw}", f"PlayResY: {ch}", "WrapStyle: 2", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        f"Style: S,{_script_font(text)},{round(size * 1.25)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,"
        "100,100,0,0,1,0,0,7,0,0,0,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        f"Dialogue: 0,0:00:00.00,0:00:05.00,S,,0,0,0,,{{\\pos({pad},{pad})}}{safe}", "",
    ])
    try:
        with tempfile.TemporaryDirectory() as td:
            ap = Path(td) / "l.ass"
            ap.write_text(ass, encoding="utf-8")
            esc = lambda q: q.as_posix().replace(":", "\\:")
            r = subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=black:s={cw}x{ch}:d=1",
                 "-vf", f"ass='{esc(ap)}':fontsdir='{esc(fonts)}':shaping=complex,format=gray",
                 "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                capture_output=True, stdin=subprocess.DEVNULL, timeout=60,
            )
        if r.returncode != 0 or len(r.stdout) < cw * ch:
            return None
        mask = Image.frombytes("L", (cw, ch), r.stdout[: cw * ch])
        box = mask.point(lambda v: 255 if v > 8 else 0).getbbox()
        if not box:
            return None
        mask = mask.crop(box)
        img = Image.new("RGBA", mask.size, tuple(fill[:3]) + (255,))
        img.putalpha(mask)
        return img
    except Exception:
        return None


def _label(d, xy, text, size, fill, anchor="mm", maxw: float | None = None):
    if text and not _latin(text):
        spr = _indic_sprite(text, int(size), tuple(fill))
        if spr is None:
            return
        if maxw and spr.width > maxw:
            from PIL import Image

            k = maxw / spr.width
            spr = spr.resize((max(1, int(spr.width * k)), max(1, int(spr.height * k))), Image.LANCZOS)
        img = d._image  # the panel being drawn on
        x, y = int(xy[0] - spr.width / 2), int(xy[1] - spr.height / 2)
        # Keep inside the panel frame (Indic letters are taller than Latin).
        x = max(10, min(img.width - 10 - spr.width, x))
        y = max(8, min(img.height - 8 - spr.height, y))
        img.alpha_composite(spr, (max(0, x), max(0, y)))
        return
    if text:
        f = _font(size)
        while maxw and size > 14 and d.textlength(text, font=f) > maxw:
            size -= 2
            f = _font(size)
        d.text(xy, text, font=f, fill=fill, anchor=anchor)


def _arrow(d, a, b, col, width=5, head=14):
    d.line([a, b], fill=col, width=width)
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    for s in (2.6, -2.6):
        d.line([b, (b[0] + head * math.cos(ang + s), b[1] + head * math.sin(ang + s))], fill=col, width=width)


def _path_point(pts, f):
    """Point at fraction f (0..1) of a polyline's length, plus the drawn prefix."""
    segs = [math.dist(pts[k], pts[k + 1]) for k in range(len(pts) - 1)]
    left, out = f * sum(segs), [pts[0]]
    for k, L in enumerate(segs):
        if left >= L:
            out.append(pts[k + 1])
            left -= L
            continue
        a, b = pts[k], pts[k + 1]
        t = left / L if L else 0
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
        break
    return out[-1], out


def _curve(p0, c, p1, n=40):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * c[0] + t * t * p1[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * c[1] + t * t * p1[1]) for t in (i / n for i in range(n + 1))]


def _panel(w: int, h: int, theme: str):
    from PIL import Image, ImageDraw

    fill, frame, _, _ = PANEL_STYLE.get(theme, PANEL_STYLE["colour"])
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([2, 2, w - 3, h - 3], radius=26, fill=fill + (255,), outline=frame + (255,), width=5)
    return img, d


def _beaker(d, cx, base_y, bw, bh, liquid, level, outline):
    x0, x1, y0 = cx - bw // 2, cx + bw // 2, base_y - bh
    ly = base_y - int(bh * level)
    d.rounded_rectangle([x0 + 6, ly, x1 - 6, base_y - 4], radius=14, fill=liquid)
    d.line([(x0, y0), (x0, base_y - 16)], fill=outline, width=6)
    d.line([(x1, y0), (x1, base_y - 16)], fill=outline, width=6)
    d.arc([x0, base_y - 34, x0 + 34, base_y], 90, 180, fill=outline, width=6)
    d.arc([x1 - 34, base_y - 34, x1, base_y], 0, 90, fill=outline, width=6)
    d.line([(x0 + 16, base_y), (x1 - 16, base_y)], fill=outline, width=6)
    d.line([(x0 - 14, y0), (x0, y0)], fill=outline, width=6)
    d.line([(x1, y0), (x1 + 14, y0)], fill=outline, width=6)


def _atom(d, x, y, r, col, label=""):
    d.ellipse([x - r, y - r, x + r, y + r], fill=col, outline=(255, 255, 255), width=3)
    d.ellipse([x - r * 0.55, y - r * 0.6, x - r * 0.1, y - r * 0.2], fill=(255, 255, 255, 120))
    if label:
        _label(d, (x, y), label, max(14, int(r * 0.8)), (255, 255, 255))


# ---------------------------------------------------------------- animations
# Each: draw(d, img, w, h, p, args, style) with p = progress 0..1.

def _molecules(d, img, w, h, p, args, st):
    a = args[0] if len(args) > 0 else "A"
    b = args[1] if len(args) > 1 else "B"
    prod = args[2] if len(args) > 2 else (a + b)
    _, frame, text, accent = st
    cy = h * 0.5
    m = _ease(min(1.0, p / 0.7))
    r = min(w, h) * 0.11
    lx = w * 0.18 + (w * 0.5 - r * 1.1 - w * 0.18) * m
    rx = w * 0.82 - (w * 0.82 - (w * 0.5 + r * 1.1)) * m
    wob = 6 * math.sin(p * 40) * (1 - m)
    _atom(d, lx, cy + wob, r, (30, 136, 229), "")
    _atom(d, lx - r * 0.9, cy - r * 0.7 + wob, r * 0.6, (66, 165, 245))
    _atom(d, rx, cy - wob, r, (229, 57, 53), "")
    _atom(d, rx + r * 0.9, cy + r * 0.7 - wob, r * 0.6, (239, 83, 80))
    if p < 0.7:
        _label(d, (w * 0.18, h * 0.83), a, 34, text)
        _label(d, (w * 0.5, h * 0.83), "+", 40, accent)
        _label(d, (w * 0.82, h * 0.83), b, 34, text)
    else:
        q = _ease((p - 0.7) / 0.3)
        for k in range(10):  # sparkle burst where they join
            ang = k * math.pi / 5
            rr = r * (1.2 + 1.3 * q)
            x, y = w * 0.5 + rr * math.cos(ang), cy + rr * math.sin(ang)
            d.line([(x, y), (x + 14 * math.cos(ang) * q, y + 14 * math.sin(ang) * q)], fill=accent, width=4)
        _label(d, (w * 0.5, h * 0.84), f"→ {prod}", 40, accent)


def _balance(d, img, w, h, p, args, st):
    left = args[0] if args else "Reactants"
    right = args[1] if len(args) > 1 else "Products"
    _, frame, text, accent = st
    cx, top = w / 2, h * 0.22
    # Tilts left first, wobbles, then levels.
    ang = math.radians(14) * (1 - _ease(p)) * math.cos(p * 9)
    arm = w * 0.29
    lx, ly = cx - arm * math.cos(ang), top + arm * math.sin(ang)
    rx, ry = cx + arm * math.cos(ang), top - arm * math.sin(ang)
    d.polygon([(cx - 40, h * 0.9), (cx + 40, h * 0.9), (cx, h * 0.84)], fill=frame)
    d.line([(cx, top), (cx, h * 0.86)], fill=frame, width=8)
    d.line([(lx, ly), (rx, ry)], fill=frame, width=8)
    d.ellipse([cx - 12, top - 12, cx + 12, top + 12], fill=accent)
    for (x, y, lab) in ((lx, ly, left), (rx, ry, right)):
        d.line([(x, y), (x - 44, y + 80)], fill=frame, width=3)
        d.line([(x, y), (x + 44, y + 80)], fill=frame, width=3)
        d.chord([x - 62, y + 52, x + 62, y + 108], 0, 180, fill=accent)
        _label(d, (x, y + 136), lab, 28, text)
    if p > 0.85:
        _label(d, (cx, h * 0.1), "Balanced!", 34, accent)


def _bubbles(d, img, w, h, p, args, st):
    what = args[0] if args else ""
    gas = args[1] if len(args) > 1 else "gas"
    _, frame, text, accent = st
    cx, base = w * 0.5, h * 0.9
    bw, bh = int(w * 0.34), int(h * 0.52)
    _beaker(d, cx, base, bw, bh, (120, 200, 240, 200), 0.62, frame)
    rnd = random.Random(7)
    for k in range(26):
        x0 = cx - bw * 0.36 + rnd.random() * bw * 0.72
        speed, phase = 0.6 + rnd.random() * 0.8, rnd.random()
        t = (p * speed * 2.2 + phase) % 1.0
        y = base - 14 - t * bh * 0.6
        r = 4 + 7 * t
        d.ellipse([x0 - r, y - r, x0 + r, y + r], outline=(255, 255, 255), width=3)
    # Gas escaping above the beaker.
    for k in range(6):
        t = (p * 1.6 + k / 6) % 1.0
        y = base - bh - 6 - t * h * 0.14
        x = cx + math.sin(t * 6 + k) * 30
        d.ellipse([x - 10, y - 10, x + 10, y + 10], outline=accent, width=3)
    _label(d, (cx, h * 0.09), f"{gas} ↑", 32, accent)
    _label(d, (cx, base - bh * 0.25), what, 26, (20, 30, 60))


def _colour(d, img, w, h, p, args, st):
    c0 = COLOURS.get((args[0] if args else "blue").lower(), (30, 136, 229))
    c1 = COLOURS.get((args[1] if len(args) > 1 else "red").lower(), (229, 57, 53))
    lab = args[2] if len(args) > 2 else ""
    _, frame, text, accent = st
    q = _ease((p - 0.15) / 0.7)
    col = tuple(int(c0[i] + (c1[i] - c0[i]) * q) for i in range(3))
    cx, base = w * 0.5, h * 0.84
    _beaker(d, cx, base, int(w * 0.36), int(h * 0.6), col + (230,), 0.62, frame)
    if 0.1 < p < 0.55:  # dropper adding a drop
        dy = (p - 0.1) / 0.45
        d.rectangle([cx - 8, h * 0.04, cx + 8, h * 0.2], fill=frame)
        d.ellipse([cx - 9, h * 0.2 + dy * h * 0.25, cx + 9, h * 0.2 + dy * h * 0.25 + 18], fill=c1)
    _label(d, (w * 0.2, h * 0.12), (args[0] if args else "").title(), 28, text)
    _label(d, (w * 0.8, h * 0.12), (args[1] if len(args) > 1 else "").title(), 28, text)
    if lab:
        _label(d, (cx, h * 0.94), lab, 26, accent)


def _heat(d, img, w, h, p, args, st):
    what = args[0] if args else ""
    out = args[1] if len(args) > 1 else "steam"
    _, frame, text, accent = st
    cx, base = w * 0.5, h * 0.74
    _beaker(d, cx, base, int(w * 0.32), int(h * 0.38), (120, 190, 255, 210), 0.55, frame)
    # Flame flicker under the beaker.
    for k in range(3):
        fl = 1 + 0.15 * math.sin(p * 50 + k)
        fx = cx + (k - 1) * 34
        d.polygon([(fx - 16, h * 0.9), (fx + 16, h * 0.9), (fx, h * 0.9 - 60 * fl)], fill=(255, 152, 0))
        d.polygon([(fx - 8, h * 0.9), (fx + 8, h * 0.9), (fx, h * 0.9 - 32 * fl)], fill=(255, 235, 59))
    d.rectangle([cx - 70, h * 0.9, cx + 70, h * 0.94], fill=frame)
    # Steam curls rising once it is hot.
    for k in range(5):
        t = (p * 1.4 + k / 5) % 1.0
        x = cx + (k - 2) * 26 + math.sin(t * 8 + k) * 12
        y = base - h * 0.3 - t * h * 0.22
        a = int(255 * (1 - 0.7 * t) * min(1.0, p * 3))
        d.arc([x - 22, y - 16, x + 22, y + 16], 190, 350, fill=(255, 255, 255, a), width=6)
    _label(d, (cx, h * 0.08), f"{what} → {out}" if what else out, 30, accent)


def _circuit(d, img, w, h, p, args, st):
    lab = args[0] if args else ""
    _, frame, text, accent = st
    x0, y0, x1, y1 = w * 0.16, h * 0.2, w * 0.84, h * 0.78
    d.rectangle([x0, y0, x1, y1], outline=frame, width=6)
    # Battery (left side).
    by = (y0 + y1) / 2
    d.rectangle([x0 - 18, by - 40, x0 + 18, by + 40], fill=(23, 38, 84))
    d.line([(x0 - 26, by - 12), (x0 + 26, by - 12)], fill=accent, width=6)
    d.line([(x0 - 14, by + 12), (x0 + 14, by + 12)], fill=accent, width=6)
    # Bulb (top middle) glows as current flows.
    bx = (x0 + x1) / 2
    glow = _ease((p - 0.2) / 0.5)
    if glow > 0:
        r = 30 + 40 * glow
        d.ellipse([bx - r, y0 - r, bx + r, y0 + r], fill=(255, 235, 59, int(90 * glow)))
    d.ellipse([bx - 26, y0 - 26, bx + 26, y0 + 26], fill=(255, 235, 59) if glow > 0.3 else (200, 200, 200),
              outline=frame, width=4)
    # Current: dots moving around the loop.
    per = 2 * ((x1 - x0) + (y1 - y0))
    for k in range(14):
        s = ((k / 14) + p * 0.9) % 1.0 * per
        if s < x1 - x0:
            x, y = x0 + s, y0
        elif s < (x1 - x0) + (y1 - y0):
            x, y = x1, y0 + s - (x1 - x0)
        elif s < 2 * (x1 - x0) + (y1 - y0):
            x, y = x1 - (s - (x1 - x0) - (y1 - y0)), y1
        else:
            x, y = x0, y1 - (s - 2 * (x1 - x0) - (y1 - y0))
        d.ellipse([x - 7, y - 7, x + 7, y + 7], fill=(79, 195, 247))
    _label(d, (bx, h * 0.92), lab or "Current flows → bulb glows", 28, accent)


def _light(d, img, w, h, p, args, st):
    mode = (args[0] if args else "reflect").lower()
    _, frame, text, accent = st
    ray = (255, 213, 79)
    q = _ease(p / 0.8)
    if mode.startswith("refr"):
        gx0, gx1 = w * 0.38, w * 0.62
        d.rectangle([gx0, h * 0.12, gx1, h * 0.88], fill=(129, 212, 250, 90), outline=frame, width=4)
        pts = [(w * 0.06, h * 0.22), (gx0, h * 0.40), (gx1, h * 0.70), (w * 0.94, h * 0.88)]
        for (nx, ny) in ((gx0, h * 0.40), (gx1, h * 0.70)):  # normals (dashed)
            for k in range(-4, 4):
                d.line([(nx - 60 + k * 0, ny), (nx + 60, ny)] if False else [(nx + k * 16, ny), (nx + k * 16 + 8, ny)],
                       fill=text, width=2)
        _label(d, (w * 0.5, h * 0.06), "Refraction: light bends", 30, accent)
    else:
        d.line([(w * 0.1, h * 0.84), (w * 0.9, h * 0.84)], fill=frame, width=10)
        d.line([(w * 0.5, h * 0.84), (w * 0.5, h * 0.2)], fill=text, width=2)
        pts = [(w * 0.12, h * 0.2), (w * 0.5, h * 0.84), (w * 0.88, h * 0.2)]
        _label(d, (w * 0.5, h * 0.08), "Angle i = angle r", 30, accent)
    seg_len = [math.dist(pts[k], pts[k + 1]) for k in range(len(pts) - 1)]
    left = q * sum(seg_len)
    for k, L in enumerate(seg_len):
        if left <= 0:
            break
        f = min(1.0, left / L)
        a, b = pts[k], pts[k + 1]
        e = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
        d.line([a, e], fill=ray, width=7)
        left -= L


def _factor_tree(d, img, w, h, p, args, st):
    try:
        n = int("".join(ch for ch in (args[0] if args else "60") if ch.isdigit()) or 60)
    except ValueError:
        n = 60
    n = max(4, min(n, 99999))
    _, frame, text, accent = st
    rows, m = [], n
    while m > 1:
        f = next((k for k in range(2, int(math.isqrt(m)) + 1) if m % k == 0), m)
        if f == m:
            break
        rows.append((f, m // f))
        m //= f
    steps = len(rows)
    shown = int(p * (steps + 1.2) + 0.001)
    x, y = w * 0.36, h * 0.12
    dx, dy = min(90, w * 0.16), min(80, (h * 0.8) / max(1, steps + 1))
    size = 38 if steps <= 4 else 30
    _label(d, (x, y), str(n), size + 6, accent)
    primes = []
    for k, (f, rest) in enumerate(rows):
        if k >= shown:
            break
        ny = y + dy
        d.line([(x, y + 22), (x - dx, ny - 20)], fill=frame, width=4)
        d.line([(x, y + 22), (x + dx, ny - 20)], fill=frame, width=4)
        d.ellipse([x - dx - 30, ny - 28, x - dx + 30, ny + 28], outline=accent, width=4)
        _label(d, (x - dx, ny), str(f), size, text)
        _label(d, (x + dx, ny), str(rest), size, text)
        primes.append(f)
        x, y = x + dx, ny
    if shown > steps:
        primes.append(m if rows else n)
        d.ellipse([x - 30, y - 28, x + 30, y + 28], outline=accent, width=4)
        _label(d, (w * 0.5, h * 0.93), f"{n} = " + " × ".join(str(q) for q in primes), 30, accent)


def _timeline(d, img, w, h, p, args, st):
    ev = [a for a in args if a][:5] or ["Start", "Middle", "End"]
    _, frame, text, accent = st
    y, x0, x1 = h * 0.52, w * 0.08, w * 0.92
    d.line([(x0, y), (x0 + (x1 - x0) * _ease(min(1.0, p / 0.25)), y)], fill=frame, width=7)
    n = len(ev)
    gap = (x1 - x0) / n
    for k, e in enumerate(ev):
        q = _ease((p - 0.2 - k * (0.65 / n)) / 0.15)
        if q <= 0:
            continue
        x = x0 + gap * (k + 0.5)
        r = 12 * q
        d.ellipse([x - r, y - r, x + r, y + r], fill=accent)
        up = k % 2 == 0
        ty = y - 20 - 50 * q if up else y + 20 + 50 * q
        d.line([(x, y), (x, ty + 6 if up else ty)], fill=frame, width=3)
        year, _, name = e.partition(" ")
        if year.strip("-").isdigit() and name:
            _label(d, (x, ty - 44 if up else ty + 22), year, 26, accent, maxw=gap * 1.7)
            _label(d, (x, ty - 16 if up else ty + 50), name, 22, text, maxw=gap * 1.7)
        else:
            _label(d, (x, ty - 14 if up else ty + 18), e, 22, text, maxw=gap * 1.7)


def _river(d, img, w, h, p, args, st):
    src = args[0] if args else "Source"
    name = args[1] if len(args) > 1 else ""
    end = args[2] if len(args) > 2 else "Sea"
    _, frame, text, accent = st
    # Mountain (top-left) and sea (bottom band).
    d.polygon([(w * 0.04, h * 0.42), (w * 0.17, h * 0.1), (w * 0.31, h * 0.42)], fill=(121, 134, 113))
    d.polygon([(w * 0.12, h * 0.21), (w * 0.17, h * 0.1), (w * 0.22, h * 0.21)], fill=(245, 245, 245))
    d.rectangle([w * 0.04, h * 0.8, w * 0.96, h * 0.95], fill=(30, 136, 229, 220))
    for k in range(6):  # waves
        x = w * 0.08 + k * w * 0.15 + 10 * math.sin(p * 8 + k)
        d.arc([x, h * 0.83, x + 40, h * 0.88], 200, 340, fill=(187, 222, 251), width=3)
    pts = (_curve((w * 0.2, h * 0.36), (w * 0.15, h * 0.62), (w * 0.48, h * 0.55), 30)
           + _curve((w * 0.48, h * 0.55), (w * 0.82, h * 0.48), (w * 0.72, h * 0.81), 30)[1:])
    head, drawn = _path_point(pts, _ease(min(1.0, p / 0.75)))
    if len(drawn) > 1:
        d.line(drawn, fill=(66, 165, 245), width=12, joint="curve")
        d.line(drawn, fill=(144, 202, 249), width=4, joint="curve")
    for k in range(5):  # little flow markers
        f = ((p * 1.5 + k / 5) % 1.0) * _ease(min(1.0, p / 0.75))
        (x, y), _ = _path_point(pts, f)
        d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(255, 255, 255))
    _label(d, (w * 0.17, h * 0.05), src, 22, text, maxw=w * 0.3)
    if p > 0.4:
        _label(d, (w * 0.62, h * 0.36), name, 30, accent, maxw=w * 0.5)
    if p > 0.75:
        _label(d, (w * 0.5, h * 0.9), end, 24, (255, 255, 255), maxw=w * 0.8)


def _route(d, img, w, h, p, args, st):
    a = args[0] if args else "A"
    b = args[1] if len(args) > 1 else "B"
    lab = args[2] if len(args) > 2 else ""
    _, frame, text, accent = st
    pa, pb = (w * 0.18, h * 0.68), (w * 0.82, h * 0.42)
    pts = _curve(pa, (w * 0.5, h * 0.08), pb, 50)
    q = _ease(min(1.0, p / 0.8))
    head, drawn = _path_point(pts, q)
    for k in range(0, len(drawn) - 1, 2):  # dashed path
        d.line([drawn[k], drawn[k + 1]], fill=accent, width=6)
    for (x, y), lab_, col in ((pa, a, (229, 57, 53)), (pb, b, (67, 160, 71))):
        d.ellipse([x - 16, y - 40, x + 16, y - 8], fill=col, outline=(255, 255, 255), width=3)
        d.polygon([(x - 12, y - 18), (x + 12, y - 18), (x, y + 6)], fill=col)
        d.ellipse([x - 6, y - 30, x + 6, y - 18], fill=(255, 255, 255))
        _label(d, (x, y + 30), lab_, 26, text, maxw=w * 0.4)
    d.ellipse([head[0] - 11, head[1] - 11, head[0] + 11, head[1] + 11], fill=(255, 255, 255), outline=accent, width=4)
    if lab:
        _label(d, (w * 0.5, h * 0.92), lab, 26, accent, maxw=w * 0.9)


def _cycle(d, img, w, h, p, args, st):
    stages = [a for a in args if a][:5] or ["Stage 1", "Stage 2", "Stage 3"]
    _, frame, text, accent = st
    n = len(stages)
    cx, cy, rx, ry = w * 0.5, h * 0.52, w * 0.3, h * 0.32
    pos = [(cx + rx * math.cos(-math.pi / 2 + 2 * math.pi * k / n),
            cy + ry * math.sin(-math.pi / 2 + 2 * math.pi * k / n)) for k in range(n)]
    for k in range(n):
        q = _ease((p - k * (0.7 / n)) / 0.18)
        if q <= 0:
            continue
        a0 = -math.pi / 2 + 2 * math.pi * (k + 0.22) / n
        a1 = -math.pi / 2 + 2 * math.pi * (k + 1 - 0.22) / n
        if k < n - 1 or p > 0.75:  # arrow to the next stage
            arc = [(cx + rx * math.cos(a0 + (a1 - a0) * t / 12), cy + ry * math.sin(a0 + (a1 - a0) * t / 12))
                   for t in range(13)]
            _, drawn = _path_point(arc, q)
            if len(drawn) > 1:
                d.line(drawn[:-1], fill=frame, width=5)
                _arrow(d, drawn[-2], drawn[-1], frame, 5, 14)
    for k, (x, y) in enumerate(pos):
        q = _ease((p - k * (0.7 / n) + 0.1) / 0.15)
        if q <= 0:
            continue
        bw = min(w * 0.36, 30 + 13 * len(stages[k]))
        x = max(14 + bw / 2, min(w - 14 - bw / 2, x))
        d.rounded_rectangle([x - bw / 2 * q, y - 24, x + bw / 2 * q, y + 24], radius=14, fill=accent)
        if q > 0.6:
            dark = sum(accent) / 3 < 150
            _label(d, (x, y), stages[k], 22, (255, 255, 255) if dark else (20, 30, 60), maxw=bw - 12)


def _growth(d, img, w, h, p, args, st):
    a = args[0] if args else "Seed"
    b = args[1] if len(args) > 1 else "Plant"
    _, frame, text, accent = st
    ground = h * 0.78
    d.rectangle([w * 0.06, ground, w * 0.94, h * 0.95], fill=(121, 85, 72))
    # Sun with turning rays.
    sx, sy = w * 0.84, h * 0.18
    for k in range(10):
        ang = k * math.pi / 5 + p * 1.5
        d.line([(sx + 34 * math.cos(ang), sy + 34 * math.sin(ang)), (sx + 50 * math.cos(ang), sy + 50 * math.sin(ang))],
               fill=(255, 213, 79), width=4)
    d.ellipse([sx - 26, sy - 26, sx + 26, sy + 26], fill=(255, 213, 79))
    cx = w * 0.42
    d.ellipse([cx - 14, ground + 10, cx + 14, ground + 30], fill=(161, 136, 127), outline=(93, 64, 55), width=3)
    g = _ease((p - 0.15) / 0.7)
    if g > 0:
        top = ground - g * h * 0.5
        d.line([(cx, ground + 12), (cx, top)], fill=(67, 160, 71), width=8)
        for k, f in enumerate((0.3, 0.55, 0.8)):
            if g > f:
                ly = ground - (ground - top) * f / g * g
                s = 1 if k % 2 == 0 else -1
                L = 52 * min(1.0, (g - f) * 4)
                d.ellipse([cx + (0 if s > 0 else -L), ly - 14, cx + (L if s > 0 else 0), ly + 10], fill=(102, 187, 106))
        if g > 0.92:
            d.ellipse([cx - 18, top - 18, cx + 18, top + 18], fill=(240, 98, 146))
            d.ellipse([cx - 7, top - 7, cx + 7, top + 7], fill=(255, 235, 59))
    _label(d, (w * 0.7, h * 0.865), a if p < 0.6 else b, 26, (255, 255, 255), maxw=w * 0.4)


def _orbit(d, img, w, h, p, args, st):
    c = args[0] if args else "Sun"
    body = args[1] if len(args) > 1 else "Earth"
    lab = args[2] if len(args) > 2 else ""
    _, frame, text, accent = st
    cx, cy, rx, ry = w * 0.5, h * 0.5, w * 0.36, h * 0.3
    d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=frame, width=3)
    for k in range(8):
        ang = k * math.pi / 4
        d.line([(cx + 40 * math.cos(ang), cy + 40 * math.sin(ang)), (cx + 54 * math.cos(ang), cy + 54 * math.sin(ang))],
               fill=(255, 183, 77), width=4)
    d.ellipse([cx - 34, cy - 34, cx + 34, cy + 34], fill=(255, 193, 7))
    _label(d, (cx, cy), c, 20, (60, 40, 0), maxw=64)
    ang = -math.pi / 2 + 2 * math.pi * p
    x, y = cx + rx * math.cos(ang), cy + ry * math.sin(ang)
    d.ellipse([x - 20, y - 20, x + 20, y + 20], fill=(30, 136, 229))
    # Night side faces away from the centre.
    away = math.degrees(math.atan2(y - cy, x - cx))
    d.pieslice([x - 20, y - 20, x + 20, y + 20], away - 90, away + 90, fill=(13, 40, 90, 200))
    _label(d, (x, y - 34 if y < cy else y + 34), body, 22, text, maxw=w * 0.35)
    if lab:
        _label(d, (w * 0.5, h * 0.94), lab, 24, accent, maxw=w * 0.9)


def _int(s: str, default: int) -> int:
    t = "".join(ch for ch in (s or "").replace("−", "-") if ch.isdigit() or ch in "+-")
    try:
        return int(t)
    except ValueError:
        return default


def _number_line(d, img, w, h, p, args, st):
    start = max(-20, min(20, _int(args[0] if args else "0", 0)))
    jump = max(-20, min(20, _int(args[1] if len(args) > 1 else "+3", 3)))
    end = start + jump
    _, frame, text, accent = st
    lo, hi = min(start, end) - 2, max(start, end) + 2
    while hi - lo > 22:
        lo, hi = lo + 1, hi - 1
    y, x0, x1 = h * 0.62, w * 0.06, w * 0.94
    X = lambda v: x0 + (x1 - x0) * (v - lo) / (hi - lo)
    _arrow(d, (x0 - 4, y), (x1 + 6, y), frame, 4, 12)
    step = 1 if hi - lo <= 12 else 2
    for v in range(lo, hi + 1):
        d.line([(X(v), y - 10), (X(v), y + 10)], fill=frame, width=3)
        if v % step == 0:
            _label(d, (X(v), y + 30), str(v), 20 if hi - lo > 12 else 24, text)
    d.ellipse([X(start) - 10, y - 10, X(start) + 10, y + 10], fill=(229, 57, 53))
    n = abs(jump)
    sgn = 1 if jump >= 0 else -1
    done = _ease(min(1.0, p / 0.85)) * n
    for k in range(n):
        f = max(0.0, min(1.0, done - k))
        if f <= 0:
            break
        a, b = X(start + sgn * k), X(start + sgn * (k + 1))
        arc = [(a + (b - a) * t / 10, y - 8 - 46 * math.sin(math.pi * t / 10)) for t in range(11)]
        _, drawn = _path_point(arc, f)
        if len(drawn) > 1:
            d.line(drawn, fill=accent, width=4)
    if p > 0.85:
        d.ellipse([X(end) - 12, y - 12, X(end) + 12, y + 12], fill=(67, 160, 71))
        _label(d, (w * 0.5, h * 0.14), f"{start} {'+' if jump >= 0 else '−'} {abs(jump)} = {end}", 34, accent)


def _fraction(d, img, w, h, p, args, st):
    num, _, den = (args[0] if args else "3/4").partition("/")
    a = max(0, _int(num, 3))
    b = max(1, min(12, _int(den, 4)))
    a = min(a, b)
    lab = args[1] if len(args) > 1 else ""
    _, frame, text, accent = st
    cx, cy, r = w * 0.36, h * 0.5, min(w, h) * 0.34
    filled = _ease(min(1.0, p / 0.85)) * a
    for k in range(b):
        f = max(0.0, min(1.0, filled - k))
        a0 = -90 + 360 * k / b
        if f > 0:
            d.pieslice([cx - r, cy - r, cx + r, cy + r], a0, a0 + 360 / b * f, fill=accent)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=frame, width=5)
    for k in range(b):
        ang = math.radians(-90 + 360 * k / b)
        d.line([(cx, cy), (cx + r * math.cos(ang), cy + r * math.sin(ang))], fill=frame, width=3)
    tx = w * 0.78
    _label(d, (tx, h * 0.38), str(a), 54, accent)
    d.line([(tx - 36, h * 0.5), (tx + 36, h * 0.5)], fill=text, width=5)
    _label(d, (tx, h * 0.62), str(b), 54, text)
    if lab:
        _label(d, (w * 0.5, h * 0.94), lab, 24, accent, maxw=w * 0.9)


_DRAW = {
    "molecules": _molecules, "balance": _balance, "bubbles": _bubbles, "colour": _colour,
    "heat": _heat, "circuit": _circuit, "light": _light, "factor_tree": _factor_tree,
    "timeline": _timeline, "river": _river, "route": _route, "cycle": _cycle, "growth": _growth,
    "orbit": _orbit, "number_line": _number_line, "fraction": _fraction,
}


def anim_frame(spec: str, w: int, h: int, p: float, theme: str = "colour"):
    """One RGBA frame (PIL Image) of an animation at progress p (0..1)."""
    from PIL import ImageDraw

    parsed = parse_anim(spec)
    img, _ = _panel(w, h, theme)
    if parsed:
        d = ImageDraw.Draw(img, "RGBA")
        _DRAW[parsed[0]](d, img, w, h, max(0.0, min(1.0, p)), parsed[1],
                         PANEL_STYLE.get(theme, PANEL_STYLE["colour"]))
    return img


def picture_frame(picture: bytes, w: int, h: int, zoom: float = 1.0, theme: str = "colour"):
    """The illustration inside the panel frame, zoomed (1.0 = fit)."""
    from PIL import Image, ImageDraw

    img, _ = _panel(w, h, theme)
    pic = Image.open(io.BytesIO(picture)).convert("RGB")
    iw, ih = w - 24, h - 24
    # Cover-crop to the inner box, then zoom from the centre.
    s = max(iw / pic.width, ih / pic.height) * zoom
    pic = pic.resize((max(iw, int(pic.width * s)), max(ih, int(pic.height * s))), Image.LANCZOS)
    left, top = (pic.width - iw) // 2, (pic.height - ih) // 2
    pic = pic.crop((left, top, left + iw, top + ih))
    mask = Image.new("L", (iw, ih), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, iw - 1, ih - 1], radius=18, fill=255)
    img.paste(pic, (12, 12), mask)
    _, frame, _, _ = PANEL_STYLE.get(theme, PANEL_STYLE["colour"])
    ImageDraw.Draw(img).rounded_rectangle([2, 2, w - 3, h - 3], radius=26, outline=frame + (255,), width=5)
    return img


def png_bytes(img) -> bytes:
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def _zoom_frames(picture: bytes, w: int, h: int, theme: str, n: int, max_zoom: float = 1.08):
    """Slow-zoom frames, fast: decode + cover-crop the picture ONCE at the
    largest zoom, then each frame is a centred crop resized (bilinear) into a
    pre-built panel — ~10x quicker than redrawing everything per frame."""
    from PIL import Image, ImageDraw

    iw, ih = w - 24, h - 24
    pic = Image.open(io.BytesIO(picture)).convert("RGB")
    bw, bh = int(iw * max_zoom) + 2, int(ih * max_zoom) + 2
    s = max(bw / pic.width, bh / pic.height)
    pic = pic.resize((max(bw, int(pic.width * s)), max(bh, int(pic.height * s))), Image.LANCZOS)
    left, top = (pic.width - bw) // 2, (pic.height - bh) // 2
    base = pic.crop((left, top, left + bw, top + bh))
    panel, _ = _panel(w, h, theme)
    mask = Image.new("L", (iw, ih), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, iw - 1, ih - 1], radius=18, fill=255)
    _, frame, _, _ = PANEL_STYLE.get(theme, PANEL_STYLE["colour"])
    rim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle([2, 2, w - 3, h - 3], radius=26, outline=frame + (255,), width=5)
    for i in range(n):
        z = 1.0 + (max_zoom - 1.0) * _ease(i / max(1, n - 1))
        cw, ch = bw / z, bh / z
        x0, y0 = (bw - cw) / 2, (bh - ch) / 2
        crop = base.resize((iw, ih), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
        img = panel.copy()
        img.paste(crop, (12, 12), mask)
        img.alpha_composite(rim)
        yield img


def write_frames(out_dir: Path, w: int, h: int, theme: str, anim: str | None = None,
                 picture: bytes | None = None) -> int:
    """PNG sequence for a scene's panel (animation once, or a slow picture zoom).
    The last frame holds on screen after the sequence ends (overlay eof repeat)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if anim:
        n = int(ANIM_SECONDS * FPS)
        for i in range(n):
            anim_frame(anim, w, h, i / (n - 1), theme).save(out_dir / f"{i:04d}.png", compress_level=1)
        return n
    if picture:
        n = int(ZOOM_SECONDS * FPS)
        for i, img in enumerate(_zoom_frames(picture, w, h, theme, n)):
            img.save(out_dir / f"{i:04d}.png", compress_level=1)
        return n
    return 0


PICTURE_STYLE = (
    "simple flat 2D cartoon illustration for an Indian school lesson, bright friendly colours, clean bold "
    "outlines, simple background, centred subject, no text, no letters, no words, no watermark: "
)
