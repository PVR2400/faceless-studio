"""Built-in 2D science / maths animations and picture panels for lesson boards.

A lesson item may carry
  - anim:    "name: arg | arg | arg" from the library below, or
  - picture: a short real-life example to illustrate (free AI image).

The board reserves a panel beside the text (left of the teacher). While the
item is spoken the panel plays the animation (or slowly zooms the picture);
afterwards the final frame stays on the board.

Everything is drawn with Pillow — free, exact and fast. Labels are Latin
(English words / chemical formulas): Pillow can't shape Indic scripts.
"""
from __future__ import annotations

import io
import math
import random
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
}

COLOURS = {
    "red": (229, 57, 53), "pink": (240, 98, 146), "orange": (255, 152, 0), "yellow": (255, 235, 59),
    "green": (67, 160, 71), "blue": (30, 136, 229), "purple": (142, 36, 170), "violet": (126, 87, 194),
    "colourless": (220, 235, 245), "colorless": (220, 235, 245), "white": (240, 240, 240),
    "brown": (141, 110, 99), "black": (40, 40, 40), "grey": (158, 158, 158), "gray": (158, 158, 158),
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
    if name == "color":
        name = "colour"
    if name not in LIBRARY:
        return None
    args = [a.strip()[:28] for a in rest.split("|")] if rest.strip() else []
    return name, [a if _latin(a) else "" for a in args]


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


def _label(d, xy, text, size, fill, anchor="mm"):
    if text:
        d.text(xy, text, font=_font(size), fill=fill, anchor=anchor)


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


_DRAW = {
    "molecules": _molecules, "balance": _balance, "bubbles": _bubbles, "colour": _colour,
    "heat": _heat, "circuit": _circuit, "light": _light, "factor_tree": _factor_tree,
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


def write_frames(out_dir: Path, w: int, h: int, theme: str, anim: str | None = None,
                 picture: bytes | None = None) -> int:
    """PNG sequence for a scene's panel (animation once, or a slow picture zoom).
    The last frame holds on screen after the sequence ends (overlay eof repeat)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if anim:
        n = int(ANIM_SECONDS * FPS)
        for i in range(n):
            anim_frame(anim, w, h, i / (n - 1), theme).save(out_dir / f"{i:04d}.png")
        return n
    if picture:
        n = int(ZOOM_SECONDS * FPS)
        for i in range(n):
            picture_frame(picture, w, h, 1.0 + 0.08 * _ease(i / (n - 1)), theme).save(out_dir / f"{i:04d}.png")
        return n
    return 0


PICTURE_STYLE = (
    "simple flat 2D cartoon illustration for a school science lesson, bright friendly colours, clean bold "
    "outlines, plain light background, centred subject, no text, no letters, no watermark: "
)
