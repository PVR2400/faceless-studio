"""Lesson polish: step pauses, YouTube chapter timestamps, exam-style thumbnails."""

import shutil
import subprocess
import wave
from types import SimpleNamespace

import pytest

from app.services.lesson_slides import (
    lesson_chapters,
    normalize_lesson,
    scene_pause,
    scene_timing,
    with_chapters,
)

LESSON = normalize_lesson({"slides": [
    {"type": "title", "title": "Real Numbers", "say": "Welcome", "items": []},
    {"type": "points", "title": "What is HCF?", "say": "Let us see", "items": [
        {"kind": "text", "show": "Highest common factor", "note": "", "say": "HCF is"}]},
    {"type": "steps", "title": "Example 1: HCF of 12 and 18", "say": "", "items": [
        {"kind": "math", "show": "12 = 2^2 \\times 3", "note": "", "say": "a"},
        {"kind": "math", "show": "HCF = 6", "note": "", "say": "b"}]},
    {"type": "steps", "title": "Example 1: HCF of 12 and 18 (continued)", "say": "", "items": [
        {"kind": "math", "show": "6 \\times 36 = 216", "note": "", "say": "c"}]},
    {"type": "question", "title": "Try it", "say": "", "items": [
        {"kind": "text", "show": "Find HCF of 8 and 20", "note": "", "say": "Pause the video"}]},
    {"type": "summary", "title": "Summary", "say": "To recap", "items": []},
]})


def test_pauses_depend_on_item_kind_and_level():
    assert scene_pause(LESSON, {"slide": 1, "reveal": 1}) == 0.45  # text line
    assert scene_pause(LESSON, {"slide": 2, "reveal": 1}) == 0.9  # maths step
    assert scene_pause(LESSON, {"slide": 2, "reveal": 2}) == 1.4  # final answer of the example
    assert scene_pause(LESSON, {"slide": 4, "reveal": 1}) == 2.5  # pause-and-try question
    assert scene_pause(LESSON, {"slide": 2, "reveal": 1}, "off") == 0.0
    assert scene_pause(LESSON, {"slide": 2, "reveal": 1}, "long") == 1.44
    assert scene_pause({**LESSON, "pause": "short"}, {"slide": 2, "reveal": 1}) == 0.54
    assert scene_pause(LESSON, {"slide": 99, "reveal": 1}) == 0.0


def test_chapters_merge_continued_and_short_sections():
    timed = [({"slide": 0, "reveal": 0}, 20), ({"slide": 1, "reveal": 0}, 15), ({"slide": 1, "reveal": 1}, 20),
             ({"slide": 2, "reveal": 1}, 30), ({"slide": 3, "reveal": 1}, 25), ({"slide": 4, "reveal": 1}, 6),
             ({"slide": 5, "reveal": 0}, 30)]
    ch = lesson_chapters(LESSON, timed)
    assert ch == [(0.0, "Introduction"), (20.0, "What is HCF?"), (55.0, "Example 1: HCF of 12 and 18"),
                  (116.0, "Summary")]  # "Try it" (6 s) folds into the example; "(continued)" isn't repeated
    assert lesson_chapters(LESSON, timed[:2]) == []  # fewer than 3 chapters -> none


def test_scene_timing_adds_rendered_pause_level():
    scenes = [SimpleNamespace(order=2, slide='{"slide": 2, "reveal": 1}', audio_duration=5.0),
              SimpleNamespace(order=1, slide='{"slide": 1, "reveal": 1}', audio_duration=4.0)]
    assert [d for _, d in scene_timing(LESSON, scenes, "off")] == [4.0, 5.0]
    assert [d for _, d in scene_timing(LESSON, scenes, "normal")] == [4.45, 5.9]


def test_with_chapters_goes_above_hashtags_and_replaces_old_block():
    ch = [(0.0, "Introduction"), (65.0, "Example 1"), (3725.0, "Summary")]
    d = with_chapters("Learn HCF.\n#cbse #maths", ch)
    assert d == "Learn HCF.\n\n⏱ Chapters\n0:00 Introduction\n1:05 Example 1\n1:02:05 Summary\n\n#cbse #maths"
    assert with_chapters(d, ch) == d
    assert with_chapters(d, []) == "Learn HCF.\n\n#cbse #maths"


def test_thumb_text_defaults_and_saved_override():
    from app.services.lesson_thumb import default_thumb_text, is_latin, thumb_text

    t = default_thumb_text(LESSON, "Chapter 1: Real Numbers (CBSE/NCERT Class 10 Mathematics) — HCF and LCM by prime factorisation")
    assert t == {"title": "Real Numbers", "tag": "HCF and LCM"}
    assert default_thumb_text(LESSON, "Quadratic equations — solving by factorisation")["title"] == "Quadratic equations"
    assert thumb_text({**LESSON, "thumb": {"title": "REAL NUMBERS", "tag": ""}}, "x")["tag"] == ""
    assert is_latin("HCF & LCM") and not is_latin("వర్గ సమీకరణాలు")


def test_lesson_thumbnail_renders_jpeg():
    from app.services.lesson_thumb import lesson_thumbnail_for

    jpg = lesson_thumbnail_for({**LESSON, "teacher": "female", "class_name": "Class 10", "subject": "Mathematics",
                                "syllabus": "cbse", "thumb": {"title": "Real Numbers", "tag": "HCF and LCM"}},
                               "", "", "Smart Study")
    assert jpg[:2] == b"\xff\xd8" and len(jpg) > 30_000
    assert lesson_thumbnail_for({**LESSON, "thumb": {"title": "వర్గ సమీకరణాలు", "tag": ""}}, "", "") is None


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_pad_audio_appends_silence(tmp_path):
    from app.workers.render_job import pad_audio

    src = tmp_path / "a.wav"
    with wave.open(str(src), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(b"\x00\x01" * 22050)  # 1 s
    dst = tmp_path / "a_p.wav"
    pad_audio(src, dst, 0.9)
    with wave.open(str(dst)) as w:
        assert abs(w.getnframes() / w.getframerate() - 1.9) < 0.05


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_colour_board_renders_with_per_line_cover_colour():
    from app.services.lesson_slides import THEMES, render_slide

    lesson = {**LESSON, "theme": "colour", "teacher": "female"}
    png, ink = render_slide(lesson, 2, 2)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    assert ink and len(ink[0]) == 5
    r, g, b = (int(ink[0][4][i:i + 2], 16) for i in (0, 2, 4))
    assert r < 0x30 and g < 0x30 and 0x30 < b < 0x50  # the dark navy board under the text
    assert len(THEMES["colour"]["palette"]) >= 5
