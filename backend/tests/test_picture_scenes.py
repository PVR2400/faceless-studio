"""Full-screen picture style for facts videos: picture choice, overlays, continuous zoom."""
import io
import shutil
import subprocess

import pytest
from PIL import Image

from app.services.claude_client import facts_request
from app.services.picture_scenes import ken_burns_slices, overlay_png, scene_picture, still_scene_png


def _lesson():
    return {
        "format": "facts", "facts_count": 2, "title": "2 Facts",
        "slides": [
            {"type": "title", "title": "2 Space Facts", "say": "x", "items": []},
            {"type": "points", "title": "#2 · Venus", "say": "", "items": [
                {"kind": "text", "show": "Spins backwards", "say": "x", "picture": "v", "picture_url": "/files/a.png"},
                {"kind": "text", "show": "Very hot", "say": "x"},
                {"kind": "text", "show": "Clouds of acid", "say": "x", "picture": "c", "picture_url": "/files/b.png"},
            ]},
            {"type": "points", "title": "#1 · మన Body", "say": "", "items": [
                {"kind": "text", "show": "206 bones", "say": "x"},
            ]},
            {"type": "summary", "title": "Recap", "say": "", "items": [{"kind": "text", "show": "Venus", "say": "x"}]},
        ],
    }


def test_scene_picture_follows_the_last_shown_picture():
    L = _lesson()
    assert scene_picture(L, 1, 1) == "/files/a.png"
    assert scene_picture(L, 1, 2) == "/files/a.png"   # no picture of its own: keeps the last one
    assert scene_picture(L, 1, 3) == "/files/b.png"
    assert scene_picture(L, 2, 1) == "/files/b.png"   # fact without pictures: nearest earlier
    assert scene_picture(L, 0, 0) in ("/files/a.png", "/files/b.png")
    assert scene_picture({"slides": [{"type": "points", "items": [{"show": "x"}]}]}, 0, 1) is None


def test_overlay_and_still_are_full_hd():
    L = _lesson()
    for si, rv in ((0, 0), (1, 1), (2, 1), (3, 1)):
        im = Image.open(io.BytesIO(overlay_png(L, si, rv, "My Channel")))
        assert im.size == (1920, 1080) and im.mode == "RGBA"
        assert im.getchannel("A").getextrema()[1] > 0     # something drawn
        assert im.getpixel((30, 540))[3] == 0        # picture still shows around the text
    pic = io.BytesIO()
    Image.new("RGB", (800, 600), (200, 50, 50)).save(pic, "PNG")
    for p in (pic.getvalue(), None):
        im = Image.open(io.BytesIO(still_scene_png(L, 1, 2, p, "", True)))
        assert im.size == (1920, 1080)


def test_ken_burns_is_continuous_within_a_picture():
    sl = ken_burns_slices([("a", 2.0), ("a", 2.0), ("b", 3.0), (None, 1.0), ("b", 1.0)])
    assert sl[3] is None
    (a0, a1), (a2, a3) = sl[0], sl[1]
    assert a1 == pytest.approx(a2)                  # no jump between two lines on one picture
    assert abs(a3 - a0) == pytest.approx(0.16, abs=1e-6)
    b, b2 = sl[2], sl[4]                            # same picture after a gap = a new move
    assert all(1.0 <= z <= 1.17 for z in b + b2)
    assert ken_burns_slices([]) == []


def test_full_screen_prompt_asks_for_many_pictures():
    assert "FULL-SCREEN PICTURE STYLE" in facts_request("space", 5, full_screen=True)
    assert "FULL-SCREEN" not in facts_request("space", 5)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_render_scene_with_zoom_and_overlay(tmp_path):
    from app.render.assemble import render_scene

    (tmp_path / "v").mkdir()
    Image.new("RGB", (1920, 1080), (20, 60, 120)).save(tmp_path / "v/p.png")
    (tmp_path / "v/ov.png").write_bytes(overlay_png(_lesson(), 1, 1))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=duration=1", "-ac", "1",
                    str(tmp_path / "a.wav")], check=True)
    out, dur = render_scene(tmp_path, {"visual": "v/p.png", "audio": "a.wav", "overlay": "v/ov.png",
                                       "kb": [1.0, 1.05], "motion": "static"}, 1, tmp_path, 26)
    assert out.exists() and dur > 1.0
