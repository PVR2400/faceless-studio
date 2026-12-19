"""Fact Shorts: scripts -> entries, descriptions, prompt, vertical frames, render."""
import io
import shutil
import subprocess

import pytest
from PIL import Image

from app.render.short_render import pick_tempo
from app.services.claude_client import shorts_request, shorts_system
from app.services.fact_shorts import (
    fact_digest, fact_slides, find_short, headline, short_background_png, short_caption_png, short_description,
    shorts_from_result, shorts_payload, word_range,
)
from app.services.lesson_slides import normalize_lesson


def _lesson():
    return {
        "format": "facts", "title": "3 Facts",
        "slides": [
            {"type": "title", "title": "3 Facts", "say": "x", "items": []},
            {"type": "points", "title": "#3 · Venus spins backwards", "say": "", "items": [
                {"kind": "text", "show": "a", "say": "Venus is odd.", "picture": "venus", "picture_url": "/files/v.png"},
                {"kind": "text", "show": "b", "say": "Its day is long.", "picture": "sun", "picture_url": "/files/s.png"},
            ]},
            {"type": "points", "title": "#2 · మన Body", "say": "", "items": [
                {"kind": "text", "show": "c", "say": "206 bones."},
            ]},
            {"type": "points", "title": "#1 · Octopus hearts", "say": "", "items": [
                {"kind": "text", "show": "d", "say": "Three hearts.", "picture": "octopus", "picture_url": "/files/o.png"},
            ]},
            {"type": "summary", "title": "Recap", "say": "", "items": [{"kind": "text", "show": "e", "say": "x"}]},
        ],
    }


def _spec(fact, pics=(1, 2, 1)):
    return {"fact": fact, "title": "Venus is weird", "description": "Why? #space", "tags": ["venus"],
            "lines": [{"say": f"line {i}", "show": f"show {i}", "pic": p} for i, p in enumerate(pics)]}


def test_fact_slides_digest_and_headline():
    L = _lesson()
    assert [n for n, _, _ in fact_slides(L)] == [3, 2, 1]
    assert headline("#12 · Big Cats") == "Big Cats"
    d = fact_digest(L)
    assert d[0]["fact"] == 3 and d[0]["pictures"] == ["venus", "sun"] and "Venus is odd." in d[0]["story"]
    assert d[1]["pictures"] == ["(one picture of this topic)"]


def test_shorts_from_result_maps_pictures_and_keeps_others():
    L = _lesson()
    out = shorts_from_result(L, [_spec(3), _spec(2, (1, 1)), _spec(9), {"fact": 1, "lines": [{"say": "x", "pic": 1}]}])
    assert [s["fact"] for s in out] == [3, 2]          # unknown fact + under-2-lines dropped
    s3 = out[0]
    assert [ln["pic"] for ln in s3["lines"]] == ["/files/v.png", "/files/s.png", "/files/v.png"]
    assert s3["title"].endswith("#Shorts") and s3["status"] == "scripted" and s3["headline"] == "Venus spins backwards"
    assert out[1]["lines"][0]["pic"] == "/files/s.png"  # fact without pictures borrows the nearest earlier one
    kept = shorts_from_result(L, [_spec(1, (1, 1))], keep=[{**s3, "status": "ready", "url": "u"}])
    assert [s["fact"] for s in kept] == [3, 1] and kept[0]["url"] == "u"


def test_lesson_keeps_shorts_and_payload():
    L = _lesson()
    L["shorts"] = shorts_from_result(L, [_spec(3)])
    N = normalize_lesson(L)
    assert find_short(N, 3) and find_short(N, 2) is None
    p = shorts_payload(N)[0]
    assert p["words"] == 6 and p["lines"] == 3 and "lines" in p


def test_word_range_and_tempo():
    lo, hi = word_range("en-IN")
    assert 100 <= lo < hi <= 140
    tlo, thi = word_range("te-IN")
    assert thi < hi
    assert pick_tempo(50) == 1.0 and pick_tempo(63) == pytest.approx(63 / 59, abs=1e-3) and pick_tempo(90) == 1.12


def test_description_links_full_video():
    s = {"description": "Why? #space"}
    d = short_description(s, "en-IN", "https://youtu.be/abc")
    assert d.startswith("▶ Watch the full video: https://youtu.be/abc") and d.endswith("#Shorts")
    assert short_description(s, "te-IN", None) == "Why? #space\n\n#Shorts"
    assert "Full video" in short_description(s, "te-IN", "https://youtu.be/x")


def test_shorts_prompt():
    sys_en = shorts_system("en-IN", 7)
    lo, hi = word_range("en-IN")
    assert f"{lo}-{hi}" in sys_en and "6 more facts" in sys_en and "#Shorts" in sys_en
    assert "#TeluguFacts" in shorts_system("te-IN", 7)
    req = shorts_request(fact_digest(_lesson()), "3 Facts")
    assert "FACT 3 — Venus spins backwards" in req and "picture 2: sun" in req


def test_vertical_frames():
    pic = io.BytesIO()
    Image.new("RGB", (1920, 1080), (40, 90, 160)).save(pic, "PNG")
    for p, head, lang in ((pic.getvalue(), "Venus spins backwards", "en-IN"), (None, "మన Body రహస్యం", "te-IN")):
        im = Image.open(io.BytesIO(short_background_png(p, head, lang)))
        assert im.size == (1080, 1920)
    cap = Image.open(io.BytesIO(short_caption_png("మన body లో two hundred six bones")))
    assert cap.size == (1080, 1920) and cap.getpixel((20, 300))[3] == 0 and cap.getchannel("A").getextrema()[1] > 0


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_render_short(tmp_path):
    from app.render.short_render import render_short

    Image.new("RGB", (1920, 1080), (20, 60, 120)).save(tmp_path / "p.png")
    lines = []
    for i in range(2):
        a = tmp_path / f"a{i}.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=duration=1", "-ac", "1",
                        str(a)], check=True)
        b = tmp_path / f"b{i}.png"
        b.write_bytes(short_background_png(None, "Venus", "en-IN"))
        c = tmp_path / f"c{i}.png"
        c.write_bytes(short_caption_png(f"line {i}"))
        lines.append({"bg": b, "cap": c, "pic": tmp_path / "p.png" if i == 0 else None, "audio": a,
                      "audio_seconds": 1.0, "pic_key": "p"})
    out = tmp_path / "s.mp4"
    secs = render_short(lines, tmp_path / "r", out)
    assert out.exists() and secs == pytest.approx(2.5, abs=0.05)
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.strip()
    assert probe == "1080,1920"
