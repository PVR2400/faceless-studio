"""English lessons + PDF study notes."""
from types import SimpleNamespace

import pytest

from app.services.lesson_notes import build_notes_pdf, notes_filename, notes_supported
from app.services.lesson_slides import add_channel_cta, normalize_lesson, video_language

EN = {
    "language": "en-IN",
    "title": "Quadratic Equations: Factorisation",
    "class_name": "Class 10",
    "subject": "Mathematics",
    "slides": [
        {"type": "title", "title": "Quadratic Equations", "say": "Used in every board exam.", "items": []},
        {"type": "points", "title": "Standard form", "say": "One form for all.", "items": [
            {"kind": "math", "show": "ax^2 + bx + c = 0", "note": "a ≠ 0", "say": "a x squared plus b x plus c"},
            {"kind": "text", "show": "Highest power is 2", "note": "", "say": "Quad means square."}]},
        {"type": "steps", "title": "Solve x² − 5x + 6 = 0", "say": "", "items": [
            {"kind": "math", "show": "x^2 - 5x + 6 = 0", "note": "given", "say": "."},
            {"kind": "math", "show": "(x-3)(x-2) = 0", "note": "", "say": "."},
            {"kind": "math", "show": "\\begin{bad}", "note": "", "say": "."}]},
        {"type": "question", "title": "Try this", "say": "", "items": [
            {"kind": "text", "show": "Solve x² + 7x + 12 = 0", "note": "", "say": "Pause the video."},
            {"kind": "math", "show": "(x+3)(x+4) = 0", "note": "", "say": "."}]},
        {"type": "summary", "title": "Remember", "say": "", "items": [
            {"kind": "math", "show": "x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}", "note": "formula", "say": "."}]},
    ],
}


def test_language_is_kept_and_video_language_prefers_the_lesson():
    lesson = normalize_lesson(EN)
    assert lesson["language"] == "en-IN"
    assert normalize_lesson({**EN, "language": "fr"})["language"] is None
    import json

    v = SimpleNamespace(kind="lesson", lesson=json.dumps(lesson))
    assert video_language(v, "te-IN") == "en-IN"
    old = SimpleNamespace(kind="lesson", lesson=json.dumps({**lesson, "language": None}))
    assert video_language(old, "te-IN") == "te-IN"  # older lessons follow the channel
    assert video_language(SimpleNamespace(kind=None, lesson=None), "te-IN") == "te-IN"


def test_lesson_prompt_is_language_aware():
    from app.services.claude_client import _LESSON_LANG, LESSON_SYSTEM

    en = LESSON_SYSTEM.format(language="English (India)", target_words=900, class_name="Class 10",
                              subject="Mathematics", **_LESSON_LANG["en"])
    te = LESSON_SYSTEM.format(language="Telugu", target_words=900, class_name="10వ తరగతి",
                              subject="గణితం", **_LESSON_LANG["te"])
    assert "x squared minus five x" in en and "(continued)" in en and "ఎక్స్" not in en
    assert "ఎక్స్ స్క్వేర్" in te and "కొనసాగింపు" in te


def test_notes_pdf_is_built_for_english_lessons():
    lesson = add_channel_cta(normalize_lesson(EN), "Hello students, welcome to Smart Study.", None, "Bye", "Smart Study")
    pdf = build_notes_pdf(lesson, "Smart Study", "https://youtu.be/x", maths_verified=True)
    assert pdf[:5] == b"%PDF-" and len(pdf) > 20_000
    assert b"/Count 1" in pdf or b"/Count 2" in pdf  # a short lesson fits on 1-2 pages
    assert notes_filename(lesson) == "quadratic-equations-factorisation-notes.pdf"


def test_notes_refuse_telugu_text():
    te = normalize_lesson({**EN, "slides": [{"type": "points", "title": "వర్గ సమీకరణాలు", "say": "", "items": []}]})
    assert not notes_supported(te)
    with pytest.raises(ValueError):
        build_notes_pdf(te)
    assert notes_supported(normalize_lesson(EN))
