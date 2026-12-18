"""Lesson mode: lesson data -> scenes, CTA slides, math fallback, slide rendering."""
import shutil

import pytest

from app.render.assemble import motion_filter, write_filter, write_timeline
from app.services.lesson_slides import (
    _layout,
    _runs,
    add_channel_cta,
    expand_scenes,
    math_ok,
    math_to_plain,
    normalize_lesson,
    render_slide,
    render_slide_png,
    sanitize_math,
)

RAW = {
    "title": "వర్గ సమీకరణాలు",
    "subject": "గణితం",
    "class_name": "10వ తరగతి",
    "slides": [
        {"type": "title", "title": "వర్గ సమీకరణాలు", "say": "స్వాగతం", "items": []},
        {
            "type": "steps",
            "title": "x² − 5x + 6 = 0",
            "say": "ఒక ఉదాహరణ",
            "items": [
                {"kind": "math", "show": "x^2-5x+6=0", "note": "ఇచ్చిన సమీకరణం", "say": "ఇది సమీకరణం"},
                {"kind": "math", "show": "$(x-3)(x-2)=0$", "note": "", "say": "కారణాంకాలు"},
                {"kind": "text", "show": "మూలాలు 3, 2", "note": "", "say": ""},  # silent
            ],
        },
        {"type": "bogus", "title": "t", "say": "", "items": [{"kind": "text", "show": "", "say": ""}]},
    ],
}


def test_normalize_coerces_types_and_math_delimiters():
    L = normalize_lesson(RAW)
    assert L["slides"][2]["type"] == "points"  # unknown type -> points
    assert L["slides"][2]["items"] == []  # empty item dropped
    items = L["slides"][1]["items"]
    assert items[0]["show"] == "$x^2-5x+6=0$"
    assert items[1]["show"] == "$(x-3)(x-2)=0$"


def test_expand_one_scene_per_spoken_unit_with_cumulative_reveal():
    units = expand_scenes(normalize_lesson(RAW))
    assert [(u["slide"], u["reveal"]) for u in units] == [(0, 0), (1, 0), (1, 1), (1, 3)]
    # The silent third item is revealed together with the previous spoken unit.
    assert units[-1]["narration"] == "కారణాంకాలు"


def test_channel_cta_slides():
    L = normalize_lesson(RAW)
    L["slides"].append({"type": "summary", "title": "s", "say": "", "items": []})
    out = add_channel_cta(L, "నమస్తే", "సబ్‌స్క్రైబ్ చేయండి", "ధన్యవాదాలు", "My Channel")
    assert out["slides"][0]["say"].startswith("నమస్తే")
    assert out["slides"][-1]["type"] == "cta" and out["slides"][-1]["say"] == "ధన్యవాదాలు"
    assert any(s["type"] == "cta" and s["say"] == "సబ్‌స్క్రైబ్ చేయండి" for s in out["slides"][1:-1])
    assert L["slides"][0]["say"] == "స్వాగతం"  # input not mutated


def test_math_validation_and_plain_fallback():
    assert math_ok(r"x=\frac{-b\pm\sqrt{b^2-4ac}}{2a}")
    assert not math_ok(r"\begin{cases} x \end{cases}")
    assert math_to_plain(r"$\frac{a}{b} \times \sqrt{x}$") == "(a)/(b) × √(x)"
    L = normalize_lesson({"slides": [{"type": "steps", "title": "t", "say": "",
                                      "items": [{"kind": "math", "show": r"\begin{x}", "say": "s"}]}]})
    assert sanitize_math(L) == [r"$\begin{x}$"]
    assert L["slides"][0]["items"][0]["kind"] == "text"


def test_mixed_script_runs_switch_fonts_only_at_script_boundaries():
    runs = _runs("x యొక్క ఘాతం 2, a ≠ 0")
    assert [te for te, _ in runs] == [False, True, False]
    assert "".join(seg for _, seg in runs) == "x యొక్క ఘాతం 2, a ≠ 0"


def test_layout_highlights_newest_item_and_overlays_math():
    L = normalize_lesson(RAW)
    L["theme"] = "board"
    events, overlays, ink = _layout(L, 1, 2, None)
    assert len(overlays) == 2  # two math PNGs
    text = "\n".join(events)
    assert "Noto Sans Telugu" in text and "1." in text and "2." in text


def test_static_motion_filter_has_no_zoom():
    vf = motion_filter("static", 90)
    assert "zoompan=z=1:" in vf and "on" not in vf.split("zoompan")[1].split(":d=")[0]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not on PATH")
def test_render_slide_png():
    png = render_slide_png(normalize_lesson(RAW), 1, 2)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    assert int.from_bytes(png[16:20], "big") == 1920


def test_whiteboard_is_default_theme_and_ink_marks_only_the_new_item():
    L = normalize_lesson(RAW)
    assert L["theme"] == "whiteboard"
    _, _, ink = _layout(L, 1, 2, None)
    assert ink and all(b[1] > 200 for b in ink)  # body rows, not the earlier item/title
    _, _, ink0 = _layout(L, 1, 0, None)
    assert ink0 and ink0[0][1] < 160  # reveal 0 writes the slide title


def test_write_timeline_bounds_and_order():
    tl = write_timeline([[0, 0, 1100, 50], [0, 60, 1100, 50]], dur=10)
    assert tl[0][0] == 0 and abs(tl[-1][1] - 2.0) < 1e-6 and tl[0][1] == tl[1][0]
    short = write_timeline([[0, 0, 5000, 50]], dur=1.0)
    assert short[-1][1] <= 0.65 + 1e-9  # never longer than ~65% of the line's voice


def test_write_filter_covers_each_box_and_moves_pen():
    fc = write_filter([[100, 200, 300, 60, "FBFBF8"], [100, 280, 200, 60]], 4.0, "FFFFFF", pen=True)
    assert "color=c=0xFBFBF8:s=300x60" in fc and "color=c=0xFFFFFF:s=200x60" in fc
    assert "[2:v]overlay" in fc and fc.endswith("[vout]")


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not on PATH")
def test_whiteboard_render_returns_tight_ink_boxes_with_board_colour():
    png, ink = render_slide(normalize_lesson(RAW), 1, 2)
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and ink
    x, y, w, h, bg = ink[0]
    assert w > 20 and h > 20 and len(bg) == 6
