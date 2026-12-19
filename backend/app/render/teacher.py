"""2D animated teacher for lesson videos.

An original flat-style character (drawn here with matplotlib, so no art
licensing) stands in the bottom-right corner of the board and talks:

- mouth: 4 shapes (closed / half / open / wide) driven by the loudness of the
  scene's narration, frame by frame (works for any language — Telugu included —
  without phoneme recognition);
- eyes: natural blinks every ~2.5–5 s;
- body: a gentle idle sway (done by the overlay position in assemble.py).

Sprites are rendered once per variant into a cache folder; each scene gets an
ffmpeg concat list (sprite + duration, run-length encoded) that assemble.py
overlays on the board.
"""
from __future__ import annotations

import math
import random
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

TW, TH = 420, 620          # sprite size (px)
MARGIN_R = 12              # gap to the right frame edge
VARIANTS = ("female", "male")
DEFAULT_VARIANT = "female"
MOUTHS = 4                 # 0 closed, 1 half, 2 open, 3 wide

_SKIN = {"female": "#C98B62", "male": "#B97A56"}
_SKIN_DARK = {"female": "#A96E4B", "male": "#9A6242"}
_HAIR = "#22160F"
_LIP = "#9A4038"
_MOUTH_IN = "#5C1F1C"


def normalize_variant(v) -> str | None:
    """'female' | 'male' | None (no teacher)."""
    return v if v in VARIANTS else None


def position(W: int, H: int) -> tuple[int, int]:
    """Top-left of the sprite on a WxH frame (bottom-right corner)."""
    return W - TW - MARGIN_R, H - TH


# Students: a classmate who asks questions / answers / jokes, standing in the
# middle of the classroom (bottom centre-left, clear of the teacher).
STUDENTS = ("boy", "girl")
SW, SH = 320, 440          # student sprite size (px)
STUDENT_CX = 800           # centre x of the student on the 1920 frame


def normalize_student(v) -> str | None:
    return v if v in STUDENTS else None


def student_position(W: int, H: int) -> tuple[int, int]:
    """Top-left of the student sprite (bottom, middle of the classroom)."""
    return int(STUDENT_CX * W / 1920) - SW // 2, H - SH


# ---------------------------------------------------------------- drawing

def _ellipse(ax, cx, cy, w, h, color, z, **kw):
    from matplotlib.patches import Ellipse

    ax.add_patch(Ellipse((cx, cy), w, h, facecolor=color, edgecolor=kw.pop("ec", "none"), zorder=z, **kw))


def _poly(ax, pts, color, z, **kw):
    from matplotlib.patches import Polygon

    ax.add_patch(Polygon(pts, closed=True, facecolor=color, edgecolor=kw.pop("ec", "none"), zorder=z, **kw))


def _arc(cx, cy, rx, ry, a0, a1, n=24):
    return [(cx + rx * math.cos(math.radians(a)), cy + ry * math.sin(math.radians(a)))
            for a in [a0 + (a1 - a0) * i / (n - 1) for i in range(n)]]


def _line(ax, pts, color, lw, z):
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=color, linewidth=lw, solid_capstyle="round", solid_joinstyle="round", zorder=z)


def draw_sprite(variant: str, mouth: int, eyes_open: bool) -> bytes:
    """One RGBA PNG (TW x TH) of the teacher with the given mouth/eye state."""
    import io

    import matplotlib

    matplotlib.use("Agg")
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import FancyBboxPatch

    skin, skin_d = _SKIN[variant], _SKIN_DARK[variant]
    fig = Figure(figsize=(TW / 100, TH / 100), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, TW)
    ax.set_ylim(TH, 0)  # y grows downward like the video frame
    ax.axis("off")
    cx = TW / 2

    female = variant == "female"
    # Long hair behind head and shoulders (female).
    if female:
        _poly(ax, _arc(cx, 215, 125, 135, 180, 360) + [(cx + 128, 420), (cx + 96, 455), (cx - 96, 455), (cx - 128, 420)],
              _HAIR, 1)

    # Torso.
    top_col = "#0F7C78" if female else "#8EC3EE"
    ax.add_patch(FancyBboxPatch((40, 420), TW - 80, 300, boxstyle="round,pad=0,rounding_size=80",
                                facecolor=top_col, edgecolor="none", zorder=2))
    # Neck + neckline.
    _poly(ax, [(cx - 30, 320), (cx + 30, 320), (cx + 34, 440), (cx - 34, 440)], skin, 3)
    _poly(ax, [(cx - 30, 330), (cx + 30, 330), (cx + 30, 352), (cx - 30, 370)], skin_d, 3.1)
    if female:
        _poly(ax, _arc(cx, 422, 52, 48, 0, 180), skin, 3.2)  # round neckline
        # Saree pallu across the left shoulder, with a gold border.
        pallu = [(cx + 20, 418), (cx + 140, 418), (TW - 40, 520), (TW - 40, 640), (cx + 30, 640), (cx + 60, 520)]
        _poly(ax, pallu, "#B0174F", 3.3)
        _line(ax, [(cx + 20, 418), (cx + 60, 520), (cx + 30, 640)], "#F2B630", 7, 3.4)
        _line(ax, [(cx + 140, 418), (TW - 40, 520)], "#F2B630", 7, 3.4)
    else:
        # Shirt collar + placket.
        _poly(ax, [(cx - 50, 410), (cx, 455), (cx - 20, 480), (cx - 70, 430)], "#F4F8FC", 3.3)
        _poly(ax, [(cx + 50, 410), (cx, 455), (cx + 20, 480), (cx + 70, 430)], "#F4F8FC", 3.3)
        _poly(ax, [(cx - 18, 440), (cx, 455), (cx + 18, 440), (cx + 18, 445), (cx, 470), (cx - 18, 445)], skin, 3.2)
        _line(ax, [(cx, 470), (cx, 640)], "#6FA6D6", 3, 3.4)
        for by in (505, 560, 615):
            _ellipse(ax, cx, by, 9, 9, "#F4F8FC", 3.5)

    # Book held in front (both hands).
    _poly(ax, [(cx - 92, 532), (cx + 92, 532), (cx + 98, 640), (cx - 98, 640)], "#F5F1E6", 4)
    _poly(ax, [(cx - 100, 524), (cx + 100, 524), (cx + 100, 540), (cx - 100, 540)], "#1E5BB8", 4.1)
    _poly(ax, [(cx - 100, 524), (cx - 86, 524), (cx - 92, 640), (cx - 106, 640)], "#1E5BB8", 4.1)
    _poly(ax, [(cx + 86, 524), (cx + 100, 524), (cx + 106, 640), (cx + 92, 640)], "#1E5BB8", 4.1)
    _ellipse(ax, cx - 108, 566, 46, 58, skin, 4.2)
    _ellipse(ax, cx + 108, 566, 46, 58, skin, 4.2)

    # Ears (+ earrings).
    _ellipse(ax, cx - 92, 250, 30, 44, skin_d, 4.5)
    _ellipse(ax, cx + 92, 250, 30, 44, skin_d, 4.5)
    if female:
        _ellipse(ax, cx - 92, 284, 14, 14, "#F2B630", 4.6)
        _ellipse(ax, cx + 92, 284, 14, 14, "#F2B630", 4.6)

    # Face.
    _ellipse(ax, cx, 245, 182, 216, skin, 5)
    _ellipse(ax, cx - 50, 290, 34, 18, "#E07A6A", 5.1, alpha=0.28)
    _ellipse(ax, cx + 50, 290, 34, 18, "#E07A6A", 5.1, alpha=0.28)

    # Hair on top (middle parting for female, side sweep for male).
    if female:
        cap = _arc(cx, 232, 97, 112, 180, 360) + [(cx + 92, 222), (cx + 40, 170), (cx, 158), (cx - 40, 170), (cx - 92, 222)]
        _poly(ax, cap, _HAIR, 6)
        _line(ax, [(cx, 132), (cx, 160)], "#B0174F", 3, 6.1)  # sindoor parting
        _ellipse(ax, cx, 208, 11, 11, "#C62828", 6.2)          # bindi
    else:
        cap = _arc(cx, 228, 96, 106, 180, 360) + [(cx + 93, 242), (cx + 84, 198), (cx + 50, 172),
                                                  (cx - 20, 164), (cx - 78, 186), (cx - 93, 242)]
        _poly(ax, cap, _HAIR, 6)

    # Eyebrows.
    _line(ax, _arc(cx - 40, 222, 24, 9, 200, 340, 10), _HAIR, 5, 6.3)
    _line(ax, _arc(cx + 40, 222, 24, 9, 200, 340, 10), _HAIR, 5, 6.3)

    # Eyes.
    for ex in (cx - 40, cx + 40):
        if eyes_open:
            _ellipse(ax, ex, 246, 36, 24, "#FFFFFF", 6.4)
            _ellipse(ax, ex, 247, 18, 18, "#3B2416", 6.5)
            _ellipse(ax, ex, 247, 8, 8, "#0E0806", 6.6)
            _ellipse(ax, ex + 4, 243, 5, 5, "#FFFFFF", 6.7)
            _line(ax, _arc(ex, 247, 18, 13, 200, 340, 10), "#1A100A", 3, 6.8)
        else:
            _line(ax, _arc(ex, 244, 18, 7, 20, 160, 10), "#1A100A", 3.5, 6.8)

    if not female:  # glasses + moustache
        from matplotlib.patches import FancyBboxPatch as _B

        for ex in (cx - 40, cx + 40):
            ax.add_patch(_B((ex - 28, 228), 56, 40, boxstyle="round,pad=0,rounding_size=12",
                            facecolor="none", edgecolor="#2A2A2A", linewidth=3.5, zorder=7))
        _line(ax, [(cx - 12, 242), (cx + 12, 242)], "#2A2A2A", 3.5, 7)

    # Nose.
    _line(ax, [(cx - 2, 258), (cx - 8, 284), (cx + 4, 288)], skin_d, 3.5, 6.4)

    # Mouth.
    my = 318
    if not female:
        _poly(ax, _arc(cx, my - 8, 36, 12, 180, 360) + [(cx + 36, my - 6), (cx, my - 12), (cx - 36, my - 6)], _HAIR, 7.5)
    if mouth == 0:
        _line(ax, _arc(cx, my - 12, 24, 12, 30, 150, 12), _LIP, 4.5, 7)
    else:
        w, h = {1: (34, 12), 2: (40, 24), 3: (34, 32)}[mouth]
        _ellipse(ax, cx, my, w, h, _MOUTH_IN, 7, ec=_LIP, linewidth=3)
        if mouth >= 2:
            _poly(ax, _arc(cx, my, w / 2 - 3, h / 2 - 3, 200, 340, 12), "#FFFFFF", 7.1)  # upper teeth
            _ellipse(ax, cx, my + h * 0.28, w * 0.55, h * 0.3, "#D9686A", 7.1)         # tongue

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100, transparent=True)
    return buf.getvalue()


def draw_student(variant: str, mouth: int, eyes_open: bool) -> bytes:
    """One RGBA PNG (SW x SH) of a student (school uniform, one hand raised)."""
    import io

    import matplotlib

    matplotlib.use("Agg")
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import FancyBboxPatch

    girl = variant == "girl"
    skin, skin_d = ("#C68A60", "#A8704A") if girl else ("#B97B55", "#9A6242")
    fig = Figure(figsize=(SW / 100, SH / 100), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, SW)
    ax.set_ylim(SH, 0)
    ax.axis("off")
    cx = SW / 2

    if girl:  # two plaits with red ribbons, behind the shoulders
        for sx in (-1, 1):
            _poly(ax, [(cx + sx * 70, 150), (cx + sx * 92, 160), (cx + sx * 90, 300), (cx + sx * 72, 300)], _HAIR, 2.4)
            _ellipse(ax, cx + sx * 81, 300, 30, 18, "#D32F2F", 2.5)

    # Raised right hand (student's right = viewer's left): "Ma'am, a doubt!"
    _poly(ax, [(cx - 112, 330), (cx - 84, 318), (cx - 118, 150), (cx - 140, 156)], "#FFFFFF", 1.5)
    _ellipse(ax, cx - 128, 136, 40, 50, skin, 1.6)

    # Uniform: white shirt, navy tie / pinafore.
    ax.add_patch(FancyBboxPatch((40, 300), SW - 80, 220, boxstyle="round,pad=0,rounding_size=60",
                                facecolor="#FFFFFF", edgecolor="#D5DCE4", linewidth=2, zorder=2))
    if girl:
        _poly(ax, [(cx - 70, 330), (cx + 70, 330), (cx + 100, SH), (cx - 100, SH)], "#1F3C88", 2.2)
    else:
        _poly(ax, [(cx - 10, 318), (cx + 10, 318), (cx + 16, 420), (cx, 440), (cx - 16, 420)], "#1F3C88", 2.2)
    _poly(ax, [(cx - 44, 300), (cx, 330), (cx - 14, 350), (cx - 54, 312)], "#F4F8FC", 2.3)
    _poly(ax, [(cx + 44, 300), (cx, 330), (cx + 14, 350), (cx + 54, 312)], "#F4F8FC", 2.3)

    # Neck, ears, face.
    _poly(ax, [(cx - 22, 250), (cx + 22, 250), (cx + 24, 320), (cx - 24, 320)], skin, 3)
    _ellipse(ax, cx - 70, 190, 24, 34, skin_d, 3.5)
    _ellipse(ax, cx + 70, 190, 24, 34, skin_d, 3.5)
    _ellipse(ax, cx, 186, 140, 164, skin, 4)
    _ellipse(ax, cx - 38, 222, 26, 14, "#E07A6A", 4.1, alpha=0.3)
    _ellipse(ax, cx + 38, 222, 26, 14, "#E07A6A", 4.1, alpha=0.3)

    # Hair.
    if girl:
        cap = _arc(cx, 178, 74, 86, 180, 360) + [(cx + 70, 170), (cx + 30, 132), (cx, 126), (cx - 30, 132), (cx - 70, 170)]
        _poly(ax, cap, _HAIR, 5)
        _line(ax, [(cx, 94), (cx, 128)], "#3A2A20", 2, 5.1)
    else:
        cap = _arc(cx, 176, 74, 84, 180, 360) + [(cx + 72, 172), (cx + 60, 140), (cx + 20, 124),
                                                 (cx - 30, 128), (cx - 64, 146), (cx - 72, 172)]
        _poly(ax, cap, _HAIR, 5)

    # Eyebrows (raised a little: curious), eyes.
    _line(ax, _arc(cx - 30, 160, 18, 8, 200, 340, 10), _HAIR, 4, 5.3)
    _line(ax, _arc(cx + 30, 160, 18, 8, 200, 340, 10), _HAIR, 4, 5.3)
    for ex in (cx - 30, cx + 30):
        if eyes_open:
            _ellipse(ax, ex, 184, 30, 22, "#FFFFFF", 5.4)
            _ellipse(ax, ex, 185, 16, 16, "#3B2416", 5.5)
            _ellipse(ax, ex, 185, 7, 7, "#0E0806", 5.6)
            _ellipse(ax, ex + 4, 181, 5, 5, "#FFFFFF", 5.7)
        else:
            _line(ax, _arc(ex, 182, 15, 6, 20, 160, 10), "#1A100A", 3, 5.8)
    _line(ax, [(cx - 2, 196), (cx - 6, 214), (cx + 3, 217)], skin_d, 3, 5.4)

    # Mouth (same 4 shapes as the teacher, a little smaller).
    my = 240
    if mouth == 0:
        _line(ax, _arc(cx, my - 10, 18, 9, 30, 150, 12), _LIP, 4, 6)
    else:
        w, h = {1: (26, 10), 2: (30, 18), 3: (26, 24)}[mouth]
        _ellipse(ax, cx, my, w, h, _MOUTH_IN, 6, ec=_LIP, linewidth=2.5)
        if mouth >= 2:
            _poly(ax, _arc(cx, my, w / 2 - 2, h / 2 - 2, 200, 340, 12), "#FFFFFF", 6.1)

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100, transparent=True)
    return buf.getvalue()


@lru_cache(maxsize=8)
def sprite_dir(variant: str) -> Path:
    """Folder with the variant's sprites (m{mouth}_e{0|1}.png), drawn once."""
    d = Path(tempfile.gettempdir()) / f"faceless-teacher-v1-{variant}"
    d.mkdir(parents=True, exist_ok=True)
    draw = draw_student if variant in STUDENTS else draw_sprite
    for m in range(MOUTHS):
        for e in (0, 1):
            p = d / f"m{m}_e{e}.png"
            if not p.exists():
                tmp = p.with_suffix(".tmp")
                tmp.write_bytes(draw(variant, m, bool(e)))
                tmp.replace(p)
    return d


# ---------------------------------------------------------------- animation

def loudness(audio: Path, fps: int) -> list[float]:
    """Per-frame RMS of the narration (mono, 16 kHz)."""
    import numpy as np

    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(audio), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
        capture_output=True, stdin=subprocess.DEVNULL, timeout=300,
    )
    if r.returncode != 0:
        return []
    pcm = np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    hop = 16000 // fps
    n = len(pcm) // hop
    if n == 0:
        return []
    frames = pcm[: n * hop].reshape(n, hop)
    return [float(v) for v in np.sqrt((frames ** 2).mean(axis=1))]


def mouth_track(levels: list[float], n_frames: int) -> list[int]:
    """Mouth shape per frame from loudness: normalized to the narration's own
    loud level, lightly smoothed, then quantized to 4 shapes. Shapes hold at
    least 2 frames so the mouth doesn't flicker."""
    if not levels:
        return [0] * n_frames
    voiced = sorted(v for v in levels if v > 0.004)
    ref = voiced[int(len(voiced) * 0.9)] if voiced else 1.0
    ref = max(ref, 1e-3)
    out, prev, held = [], 0, 0
    for i in range(n_frames):
        a = levels[i] if i < len(levels) else 0.0
        b = levels[i - 1] if 0 < i <= len(levels) else a
        x = (0.65 * a + 0.35 * b) / ref
        m = 0 if x < 0.14 else 1 if x < 0.42 else 2 if x < 0.78 else 3
        if m != prev and held < 2:
            m = prev
        held = held + 1 if m == prev else 1
        out.append(m)
        prev = m
    return out


def blink_track(n_frames: int, fps: int, seed: int) -> list[int]:
    """1 = eyes open, 0 = closed (3-frame blinks every ~2.5–5 s)."""
    rng = random.Random(seed)
    eyes = [1] * n_frames
    t = rng.uniform(0.8, 2.5)
    while True:
        f = int(t * fps)
        if f >= n_frames:
            break
        for k in range(f, min(n_frames, f + 3)):
            eyes[k] = 0
        t += rng.uniform(2.5, 5.0)
    return eyes


def concat_list(variant: str, audio: Path, dur: float, fps: int, out: Path, seed: int = 0,
                silent: bool = False) -> Path:
    """Write an ffmpeg concat list animating the teacher (or a student) for
    one scene. silent=True: listens (mouth closed, still blinks)."""
    d = sprite_dir(variant)
    n = max(1, int(round(dur * fps)))
    mouths = [0] * n if silent else mouth_track(loudness(audio, fps), n)
    eyes = blink_track(n, fps, seed)
    runs: list[list] = []
    for m, e in zip(mouths, eyes):
        name = f"m{m}_e{e}.png"
        if runs and runs[-1][0] == name:
            runs[-1][1] += 1
        else:
            runs.append([name, 1])
    lines = []
    for name, k in runs:
        lines.append(f"file '{(d / name).as_posix()}'\nduration {k / fps:.5f}\n")
    lines.append(f"file '{(d / runs[-1][0]).as_posix()}'\n")  # concat needs the last file twice
    out.write_text("".join(lines), encoding="utf-8")
    return out
