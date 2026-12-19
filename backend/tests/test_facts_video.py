"""Facts videos: countdown of N facts on the lesson pipeline."""
from app.routers.videos import _lesson_create_extras
from app.schemas import VideoCreate
from app.services.claude_client import FACTS_SYSTEM, _LESSON_LANG, _anim_lib, facts_word_budget
from app.services.lesson_slides import lesson_chapters, normalize_lesson


def test_facts_prompt_formats_and_keeps_classroom_rules():
    text = FACTS_SYSTEM.format(language="English", n_facts=10, target_words=1500, anim_library=_anim_lib(),
                               **facts_word_budget(1500, 10), **_LESSON_LANG["en"])
    assert "counting DOWN from #10 to #1" in text
    assert 'speaker = "student"' in text          # classroom student rules shared with lessons
    assert "notes / important questions PDF" not in text  # lesson-only CTA removed
    assert "subscribe for a new facts video" in text
    assert "{" not in text.replace("{{", "")      # every placeholder filled


def test_word_budget_varies_per_fact():
    b = facts_word_budget(1540, 10)
    assert b["short_words"] < b["per_fact_words"] < b["long_words"]
    assert 120 <= b["per_fact_words"] <= 150


def test_create_extras_and_normalize_keep_facts_format():
    p = VideoCreate(channel_id=1, topic="Space facts", kind="lesson", lesson_format="facts", facts_count=40,
                    language="en-IN")
    extra = _lesson_create_extras(p)
    assert extra["format"] == "facts" and extra["facts_count"] == 15
    lesson = normalize_lesson({**extra, "slides": []})
    assert lesson["format"] == "facts" and lesson["facts_count"] == 15
    assert "format" not in _lesson_create_extras(VideoCreate(channel_id=1, topic="x", kind="lesson"))


def test_fact_slides_become_youtube_chapters():
    lesson = normalize_lesson({"format": "facts", "slides": [
        {"type": "title", "title": "10 Space Facts", "say": "Hook", "items": []},
        {"type": "points", "title": "#10 · Venus spins backwards", "say": "", "items": [
            {"kind": "text", "show": "A day on Venus", "note": "", "say": "x"}]},
        {"type": "points", "title": "#9 · Neutron stars", "say": "", "items": [
            {"kind": "text", "show": "A spoon weighs a mountain", "note": "", "say": "x"}]},
    ]})
    timed = [({"slide": 0, "reveal": 0}, 15.0), ({"slide": 1, "reveal": 1}, 60.0), ({"slide": 2, "reveal": 1}, 60.0)]
    titles = [t for _, t in lesson_chapters(lesson, timed)]
    assert titles == ["Introduction", "#10 · Venus spins backwards", "#9 · Neutron stars"]
