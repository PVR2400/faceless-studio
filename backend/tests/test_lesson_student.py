"""Classroom student: student lines in lessons (bubble, voice, render)."""
import io
import shutil
from pathlib import Path

import pytest

from app.render import assemble
from app.render.teacher import SH, SW, concat_list, draw_student, normalize_student, student_position
from app.services.claude_client import _lesson_digest, _syllabus_label
from app.services.lesson_slides import (
    STUDENT_VOICES,
    _layout,
    expand_scenes,
    normalize_lesson,
    scene_student,
    student_variant,
    student_voice,
)


def _lesson(**kw):
    return normalize_lesson({
        "theme": "colour", "teacher": kw.get("teacher", "female"), "title": "Fractions",
        **({"student": kw["student"]} if "student" in kw else {}),
        "slides": [{"type": "steps", "title": "Add", "say": "", "items": [
            {"kind": "math", "show": "\\frac{1}{2}+\\frac{1}{3}", "note": "", "say": "Let's add."},
            {"kind": "math", "show": "x", "note": "n", "say": "Ma'am, two by five?", "speaker": "student",
             "anim": "balance: a | b"},
            {"kind": "math", "show": "=\\frac{5}{6}", "note": "", "say": "Nice try!"},
        ]}],
    })


def test_normalize_keeps_student_line_as_plain_bubble_text():
    it = _lesson()["slides"][0]["items"][1]
    assert it["speaker"] == "student"
    assert it["kind"] == "text" and it["note"] == "" and "anim" not in it
    assert it["show"] == "x"


def test_student_scenes_voice_and_variant():
    lesson = _lesson()
    assert [u["reveal"] for u in expand_scenes(lesson)] == [1, 2, 3]
    assert scene_student(lesson, {"slide": 0, "reveal": 2}) == "boy"
    assert scene_student(lesson, {"slide": 0, "reveal": 3}) is None
    assert scene_student(lesson, {"slide": 9, "reveal": 1}) is None
    assert student_voice(lesson) == STUDENT_VOICES["boy"]
    assert student_variant(_lesson(teacher="male")) == "girl"
    assert student_variant(_lesson(student="girl")) == "girl"


def test_board_skips_student_line_and_numbers_teacher_items():
    lesson = _lesson()
    events, _overlays, ink = _layout(lesson, 0, 2, None)
    text = "\n".join(events)
    assert "two by five" not in text and "x" in text  # bubble shows the short line
    assert ink == []  # nothing new is handwritten on the board on a student line
    events3, _o, ink3 = _layout(lesson, 0, 3, None)
    joined = "\n".join(events3)
    assert "2." in joined and "3." not in joined  # student line does not take a step number
    assert ink3


def test_student_sprites_and_silent_teacher(tmp_path):
    from PIL import Image

    for v in ("boy", "girl"):
        im = Image.open(io.BytesIO(draw_student(v, 2, True)))
        assert im.size == (SW, SH)
    assert normalize_student("boy") == "boy" and normalize_student("x") is None
    x, y = student_position(1920, 1080)
    assert y == 1080 - SH and 0 < x < 1920 - SW
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
    out = concat_list("female", Path("missing.wav"), 1.0, 30, tmp_path / "t.txt", silent=True)
    assert "m0_e" in out.read_text() and "m2_e" not in out.read_text()


def test_write_filter_overlays_student_after_teacher():
    fc = assemble.write_filter([], 2.0, "0F1B3D", False, teacher_in=2, student_in=3)
    assert "[3:v]fps=30,format=rgba[stu]" in fc
    assert fc.index("[tch]") < fc.index("[stu]")
    assert fc.endswith("[bs]format=yuv420p[vout]")


def test_digest_marks_student_lines_and_inter_syllabus():
    assert "(student) Ma'am, two by five?" in _lesson_digest(_lesson())
    assert "Intermediate" in _syllabus_label("ap_ts", "Inter 1st Year")
    assert "SSC" in _syllabus_label("ap_ts", "Class 10")
    assert "CBSE" in _syllabus_label("cbse", "Class 10")
