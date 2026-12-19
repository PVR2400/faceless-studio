"""Facts videos: countdown of N facts on the lesson pipeline."""
from app.routers.videos import _lesson_create_extras
from app.schemas import VideoCreate
from app.services.claude_client import facts_system, facts_word_budget
from app.services.lesson_slides import lesson_chapters, normalize_lesson


def test_facts_prompt_formats_for_both_languages():
    for lang in ("en-IN", "te-IN"):
        text = facts_system(lang, 7, 1900)
        assert "counting DOWN from #7 to #1" in text
        assert "about 105 seconds" in text
        assert 'speaker = "student"' not in text     # no classroom characters in facts
        assert "do NOT ask to like/share/subscribe" in text  # the creator's clips do that
        assert "{" not in text.replace("{{", "")     # every placeholder filled
    assert "Telugu-English mix" in facts_system("te-IN", 7, 1900)
    assert "| Telugu Facts" in facts_system("te-IN", 7, 1900)
    assert "Telugu-English mix" not in facts_system("en-IN", 7, 1900)


def test_word_budget_targets_90_to_120_seconds_per_fact():
    b = facts_word_budget(1900, 7)
    assert 230 <= b["per_fact_words"] <= 260
    assert b["min_fact_words"] < b["per_fact_words"]


def test_create_extras_and_normalize_keep_facts_format():
    p = VideoCreate(channel_id=1, topic="Space facts", kind="lesson", lesson_format="facts", facts_count=40,
                    language="en-IN")
    extra = _lesson_create_extras(p)
    assert extra["format"] == "facts" and extra["facts_count"] == 15
    p7 = VideoCreate(channel_id=1, topic="Space facts", kind="lesson", lesson_format="facts", language="te-IN")
    assert _lesson_create_extras(p7)["facts_count"] == 7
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
