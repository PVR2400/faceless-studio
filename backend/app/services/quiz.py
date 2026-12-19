"""Quiz moments for facts videos ("Guess first!").

On 2-3 facts the HOOK line becomes a quiz: the narrator asks a question with
three options, then a 3-2-1 countdown runs in silence while a card shows the
question and options A/B/C. The next line reveals the answer, and the card
comes back for a few seconds with the right option in green.

Item field (lesson JSON): "quiz": {"q": str, "options": [a, b, c], "answer": 0-2}
Claude writes it as one string: "question | option A | option B | option C | B".
"""
from __future__ import annotations

import io

W, H = 1920, 1080
QUIZ_SECONDS = 3.0      # silent countdown after the question
REVEAL_SECONDS = 3.5    # answer card at the start of the next line
LETTERS = "ABC"
GREEN = (46, 204, 113)
PANEL = (14, 18, 38)
PANEL_BOX = (210, 150, 1710, 860)


def parse_quiz(raw) -> dict | None:
    """'q | a | b | c | B' (or a dict) -> {"q", "options", "answer"}; None if unusable."""
    if isinstance(raw, dict):
        q = " ".join(str(raw.get("q") or "").split())
        opts = [" ".join(str(o or "").split()) for o in (raw.get("options") or [])]
        ans = raw.get("answer")
    elif isinstance(raw, str) and raw.count("|") >= 4:
        parts = [" ".join(p.split()) for p in raw.split("|")]
        q, opts, ans = parts[0], parts[1:4], parts[4].strip().upper()[:1]
        ans = LETTERS.index(ans) if ans and ans in LETTERS else None
    else:
        return None
    if not q or len(opts) != 3 or not all(opts) or not isinstance(ans, int) or not 0 <= ans <= 2:
        return None
    if len({o.lower() for o in opts}) < 3:
        return None
    return {"q": q[:160], "options": [o[:60] for o in opts], "answer": ans}


def quiz_label(language: str | None) -> str:
    return "QUIZ TIME" if (language or "").startswith("en") else "Quiz Time"


def quiz_card_png(quiz: dict, reveal: bool = False, language: str | None = None) -> bytes:
    """Transparent 1920x1080 overlay: dimmed screen + question + options A/B/C
    (reveal: the right option green with a tick, the others faded)."""
    from PIL import Image, ImageDraw

    from app.services.facts_thumb import RED
    from app.services.lesson_thumb import _HEAVY, _font
    from app.services.picture_scenes import YELLOW, _card, _wrap

    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _card(img, (0, 0, W, H), radius=0, fill=(0, 0, 0, 105))
    x0, y0, x1, y1 = PANEL_BOX
    _card(img, (x0, y0, x1, y1), radius=36, fill=PANEL + (235,))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x0, y0, x1, y1], radius=36, outline=YELLOW + (255,), width=5)

    # Label pill
    f = _font(_HEAVY, 46)
    label = "ANSWER" if reveal else quiz_label(language)
    tw = d.textlength(label, font=f)
    asc, desc = f.getmetrics()
    px = (W - tw) / 2 - 30
    d.rounded_rectangle([px, y0 - 34, px + tw + 60, y0 - 34 + asc + desc + 20], radius=18,
                        fill=(GREEN if reveal else RED) + (255,), outline=(255, 255, 255, 255), width=4)
    d.text((px + 30, y0 - 34 + 9), label, font=f, fill="white")

    # Question
    sprites, _ = _wrap(quiz["q"], 62, x1 - x0 - 140, 2)
    y = y0 + 70
    for s in sprites:
        img.alpha_composite(s, ((W - s.width) // 2, y))
        y += s.height + 8
    y = max(y + 36, y0 + 250)

    # Options
    row_h, gap = 132, 26
    bx0, bx1 = x0 + 90, x1 - 90
    fl = _font(_HEAVY, 60)
    for i, opt in enumerate(quiz["options"]):
        right = reveal and i == quiz["answer"]
        faded = reveal and not right
        fill = (GREEN + (255,)) if right else ((40, 46, 72, 150) if faded else (40, 46, 72, 255))
        d.rounded_rectangle([bx0, y, bx1, y + row_h], radius=26, fill=fill,
                            outline=(255, 255, 255, 90 if faded else 200), width=3)
        cx, cy, r = bx0 + 78, y + row_h // 2, 46
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, 255) if right else YELLOW + (255 if not faded else 120,))
        lw = d.textlength(LETTERS[i], font=fl)
        la, ld = fl.getmetrics()
        d.text((cx - lw / 2, cy - (la + ld) / 2 + 3), LETTERS[i], font=fl, fill=(20, 24, 40, 255))
        osp, _ = _wrap(opt, 58, bx1 - bx0 - 260, 1)
        if osp:
            s = osp[0]
            if faded:
                s = s.copy()
                s.putalpha(s.getchannel("A").point(lambda a: a * 45 // 100))
            img.alpha_composite(s, (cx + r + 40, cy - s.height // 2))
        if right:  # tick
            tx = bx1 - 110
            d.line([(tx, cy + 4), (tx + 26, cy + 30), (tx + 70, cy - 30)], fill=(255, 255, 255, 255), width=14,
                   joint="curve")
        y += row_h + gap
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def quiz_digit_png(n: int) -> bytes:
    """Transparent overlay: a big yellow countdown number at the panel's top-right corner."""
    from PIL import Image, ImageDraw

    from app.services.lesson_thumb import _HEAVY, _font
    from app.services.picture_scenes import INK, YELLOW

    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy, r = PANEL_BOX[2] - 20, PANEL_BOX[1] + 10, 92
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=YELLOW + (255,), outline=INK + (255,), width=8)
    f = _font(_HEAVY, 120)
    t = str(n)
    tw = d.textlength(t, font=f)
    asc, desc = f.getmetrics()
    d.text((cx - tw / 2, cy - (asc + desc) / 2 + 6), t, font=f, fill=INK)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def quiz_windows(scene_seconds: float, count_seconds: float, tail: float) -> list[tuple[float, float]]:
    """Time windows of the 3, 2, 1 digits inside a quiz scene (the silent end)."""
    end = max(0.0, scene_seconds - tail)
    start = max(0.0, end - count_seconds)
    step = (end - start) / 3 if end > start else 0
    return [(round(start + i * step, 3), round(start + (i + 1) * step, 3)) for i in range(3)]


def scene_quiz(lesson: dict, spec: dict) -> tuple[dict | None, bool]:
    """(quiz, is_reveal) for a scene {slide, reveal}: the quiz item itself, or
    the line right after it (the reveal)."""
    try:
        si, rv = int(spec.get("slide", 0)), int(spec.get("reveal", 0))
        items = lesson["slides"][si].get("items") or []
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        return None, False
    if 0 < rv <= len(items) and isinstance(items[rv - 1].get("quiz"), dict):
        return items[rv - 1]["quiz"], False
    if 1 < rv <= len(items) and isinstance(items[rv - 2].get("quiz"), dict):
        return items[rv - 2]["quiz"], True
    return None, False
