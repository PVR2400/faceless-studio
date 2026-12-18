"""Built-in lesson animations and picture panels."""

import io
import shutil

import pytest

from app.services.lesson_anim import LIBRARY, anim_frame, parse_anim, picture_frame, write_frames
from app.services.lesson_slides import _layout, normalize_lesson, panel_box, slide_visual_items


def test_parse_anim_accepts_library_only():
    assert parse_anim("molecules: H2 | O2 | H2O") == ("molecules", ["H2", "O2", "H2O"])
    assert parse_anim("Color: blue | red") == ("colour", ["blue", "red"])
    assert parse_anim("factor tree: 60") == ("factor_tree", ["60"])
    assert parse_anim("explosion: big") is None and parse_anim("") is None
    assert parse_anim("bubbles: జింక్ | H2")[1] == ["జింక్", "H2"]  # Telugu/Hindi labels kept


@pytest.mark.parametrize("name", sorted(LIBRARY))
def test_every_animation_draws_start_and_end(name):
    spec = {"factor_tree": "factor_tree: 360", "light": "light: refract"}.get(name, f"{name}: A | B | C")
    for p in (0.0, 0.5, 1.0):
        img = anim_frame(spec, 460, 345, p, "colour")
        assert img.size == (460, 345) and img.getbbox()


def test_picture_frame_and_frame_sequences(tmp_path):
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (512, 512), (200, 120, 40)).save(buf, "PNG")
    img = picture_frame(buf.getvalue(), 460, 345, 1.08, "whiteboard")
    assert img.size == (460, 345)
    n = write_frames(tmp_path / "a", 200, 150, "colour", anim="balance: L | R")
    assert n == len(list((tmp_path / "a").glob("*.png"))) > 60
    assert write_frames(tmp_path / "b", 200, 150, "colour", picture=buf.getvalue()) > 60


def test_lesson_keeps_visuals_and_layout_reserves_the_panel():
    lesson = normalize_lesson({"theme": "colour", "teacher": "female", "slides": [{"type": "points", "title": "T", "say": "", "items": [
        {"kind": "text", "show": "a", "note": "", "say": "a", "anim": "heat: water | steam"},
        {"kind": "text", "show": "b", "note": "", "say": "b", "picture": "egg frying", "picture_url": "/files/x.png"},
        {"kind": "text", "show": "c", "note": "", "say": "c", "anim": "nonsense: 1"},
    ]}]})
    items = lesson["slides"][0]["items"]
    assert items[0]["anim"] == "heat: water | steam" and items[1]["picture_url"] == "/files/x.png"
    assert "anim" not in items[2]
    assert slide_visual_items(lesson["slides"][0]) == [0, 1]
    _, overlays, _ = _layout(lesson, 0, 1, None)
    px, py, _, _ = panel_box(lesson)
    assert any(x == px and y == py for _, x, y in overlays)  # the animation's first frame on the board


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_write_filter_overlays_animation():
    from app.render.assemble import write_filter

    fc = write_filter([], 3.0, "0F1B3D", pen=False, teacher_in=2, anim_in=3, anim_xy=(1000, 205))
    assert "[3:v]fps=30,format=rgba[anm]" in fc and "overlay=x=1000:y=205:eof_action=repeat" in fc
    assert fc.index("[anm]overlay") < fc.index("[tch]")  # teacher stands in front of the panel


def test_subject_animations_parse_and_editor_list():
    from app.routers.videos import _lesson_visuals

    assert parse_anim("timeline: 1526 Babur | 1556 Akbar")[0] == "timeline"
    assert parse_anim("map: Lisbon | Calicut")[0] == "route"  # maps are drawn as routes
    assert parse_anim("number line: -3 | +5") == ("number_line", ["-3", "+5"])
    vis = _lesson_visuals({"slides": [{"items": [
        {"show": "a", "anim": "river: Gangotri | Ganga | Bay of Bengal"},
        {"show": "b", "picture": "a Mughal emperor in his court"},
        {"show": "c", "anim": "bogus: x"},
    ]}]})
    assert vis["0:1"]["kind"] == "anim" and "Ganga" in vis["0:1"]["label"]
    assert vis["0:2"] == {"kind": "picture", "label": "a Mughal emperor in his court", "ready": False, "url": None}
    assert "0:3" not in vis


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_indic_labels_are_drawn():
    from app.services.lesson_anim import _indic_sprite

    spr = _indic_sprite("గంగా నది", 30, (255, 213, 79))
    assert spr is not None and spr.width > 40 and spr.height > 15
    assert _indic_sprite("नीला", 30, (255, 255, 255)) is not None
    # The label really lands on the panel: Telugu label differs from an empty one.
    a = anim_frame("growth: విత్తనం | మొక్క", 460, 345, 1.0, "colour")
    b = anim_frame("growth: | ", 460, 345, 1.0, "colour")
    assert a.tobytes() != b.tobytes()
