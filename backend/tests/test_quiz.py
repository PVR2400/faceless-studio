"""Facts quiz moments + US/UK targeting of English facts."""
import io
import shutil
import subprocess

import pytest
from PIL import Image

from app.services.claude_client import RECENT_AUDIENCE, RECENT_SYSTEM, facts_request, facts_system
from app.services.lesson_slides import normalize_lesson, scene_pause
from app.services.picture_scenes import overlay_png
from app.services.quiz import (
    QUIZ_SECONDS, parse_quiz, quiz_card_png, quiz_digit_png, quiz_windows, scene_quiz,
)

Q = "How many hearts does an octopus have? | One | Three | Five | B"


def _lesson(pause="off"):
    return normalize_lesson({
        "format": "facts", "quiz": True, "pause": pause,
        "slides": [
            {"type": "title", "title": "T", "say": "x", "items": []},
            {"type": "points", "title": "#2 · Octopus", "say": "", "items": [
                {"kind": "text", "show": "How many hearts?", "say": "Guess: A, B or C?", "quiz": Q},
                {"kind": "text", "show": "Three hearts", "say": "The answer is B."},
                {"kind": "text", "show": "Blue blood", "say": "And blue blood."},
            ]},
        ],
    })


def test_parse_quiz():
    assert parse_quiz(Q) == {"q": "How many hearts does an octopus have?", "options": ["One", "Three", "Five"],
                             "answer": 1}
    assert parse_quiz({"q": "Q?", "options": ["a", "b", "c"], "answer": 2})["answer"] == 2
    for bad in ("", "Q? | a | b | c", "Q? | a | b | c | D", "Q? | a | a | c | A", "Q? |  | b | c | A",
                {"q": "Q", "options": ["a", "b"], "answer": 0}, 5):
        assert parse_quiz(bad) is None


def test_lesson_keeps_quiz_and_scene_detection():
    L = _lesson()
    assert L["quiz"] is True
    assert L["slides"][1]["items"][0]["quiz"]["answer"] == 1
    assert "quiz" not in L["slides"][1]["items"][1]
    assert scene_quiz(L, {"slide": 1, "reveal": 1}) == (L["slides"][1]["items"][0]["quiz"], False)
    assert scene_quiz(L, {"slide": 1, "reveal": 2})[1] is True     # the reveal line
    assert scene_quiz(L, {"slide": 1, "reveal": 3}) == (None, False)
    assert scene_quiz(L, {"slide": 9, "reveal": 1}) == (None, False)


def test_quiz_countdown_pause_even_when_pauses_off():
    L = _lesson("off")
    assert scene_pause(L, {"slide": 1, "reveal": 1}) == QUIZ_SECONDS
    assert scene_pause(L, {"slide": 1, "reveal": 2}) == 0.0
    w = quiz_windows(6.35, 3.0, 0.35)
    assert w[0][0] == pytest.approx(3.0) and w[-1][1] == pytest.approx(6.0) and len(w) == 3


def test_cards_and_overlay():
    q = parse_quiz(Q)
    for reveal in (False, True):
        im = Image.open(io.BytesIO(quiz_card_png(q, reveal, "en-IN")))
        assert im.size == (1920, 1080) and im.mode == "RGBA"
    te = parse_quiz("మన body లో ఏ bone కి connection లేదు? | Hyoid bone | Skull | Femur | A")
    assert Image.open(io.BytesIO(quiz_card_png(te, True, "te-IN"))).size == (1920, 1080)
    assert Image.open(io.BytesIO(quiz_digit_png(3))).getchannel("A").getextrema()[1] == 255
    # Full-screen picture style: no caption under the quiz card (bottom stays clear).
    L = _lesson()
    ov_quiz = Image.open(io.BytesIO(overlay_png(L, 1, 1)))
    ov_next = Image.open(io.BytesIO(overlay_png(L, 1, 2)))
    assert ov_quiz.getpixel((960, 1000))[3] == 0 and ov_next.getpixel((960, 960))[3] > 0


def test_quiz_prompt():
    assert "QUIZ MOMENTS: on 3 of the facts" in facts_request("space", 7, quiz=True)
    assert "on 2 of the facts" in facts_request("space", 5, quiz=True)
    assert "QUIZ" not in facts_request("space", 7)


def test_english_facts_target_us_uk():
    en = facts_system("en-IN", 7, 1500)
    assert "US and UK facts channels" in en and "USA and the UK" in en and "Fahrenheit" in en
    te = facts_system("te-IN", 7, 1500)
    assert "Telugu" in te and "USA" not in te
    r = RECENT_SYSTEM.format(today="2026-12-19", n=5, audience_pref=RECENT_AUDIENCE["en"])
    assert "USA and the UK" in r


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_apply_quiz_render(tmp_path):
    from app.render.assemble import apply_quiz, render_scene

    (tmp_path / "visuals").mkdir()
    Image.new("RGB", (1920, 1080), (30, 70, 130)).save(tmp_path / "visuals/bg.png")
    q = parse_quiz(Q)
    (tmp_path / "visuals/q.png").write_bytes(quiz_card_png(q))
    for n in (3, 2, 1):
        (tmp_path / f"visuals/d{n}.png").write_bytes(quiz_digit_png(n))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=duration=1", "-af",
                    "apad=pad_dur=3", "-ac", "1", str(tmp_path / "a.wav")], check=True)
    f, d = render_scene(tmp_path, {"visual": "visuals/bg.png", "audio": "a.wav", "motion": "static"}, 0, tmp_path, 26)
    out = apply_quiz(tmp_path, {"card": "visuals/q.png", "digits": [f"visuals/d{n}.png" for n in (3, 2, 1)],
                                "count": 3.0}, f, d, 0, tmp_path, 26)
    assert out.exists() and out != f
    rev = apply_quiz(tmp_path, {"card": "visuals/q.png", "reveal": True}, f, d, 1, tmp_path, 26)
    assert rev.exists()
