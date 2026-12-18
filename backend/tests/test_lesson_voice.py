"""Lesson syllabus (CBSE / AP-TS) and teacher voice settings."""

from app.routers.videos import _lesson_create_extras
from app.schemas import VideoCreate
from app.services.lesson_slides import clean_voice, normalize_lesson, syllabus_label


def test_clean_voice_accepts_known_models_only():
    assert clean_voice({"model": "bulbul:v3", "id": "Ishita"}) == {"model": "bulbul:v3", "id": "ishita"}
    assert clean_voice({"model": "bulbul:v4-flash", "id": "simran_en_narration"})["id"] == "simran_en_narration"
    assert clean_voice({"model": "bulbul:v9", "id": "ishita"}) is None
    assert clean_voice({"model": "bulbul:v3", "id": "bad id; drop"}) is None
    assert clean_voice({"model": "bulbul:v3", "id": ""}) is None
    assert clean_voice(None) is None


def test_normalize_keeps_syllabus_and_voice():
    raw = {"syllabus": "cbse", "voice": {"model": "bulbul:v3", "id": "shubh"}, "slides": []}
    out = normalize_lesson(raw)
    assert out["syllabus"] == "cbse" and out["voice"] == {"model": "bulbul:v3", "id": "shubh"}
    bad = normalize_lesson({"syllabus": "icse", "voice": {"model": "x", "id": "y"}, "slides": []})
    assert "syllabus" not in bad and "voice" not in bad


def test_syllabus_label_defaults_to_state_board_for_old_lessons():
    assert "CBSE" in syllabus_label({"syllabus": "cbse"})
    assert "Telangana" in syllabus_label({}) and "Telangana" in syllabus_label("")


def test_create_extras_defaults_by_language_and_keeps_voice():
    en = _lesson_create_extras(VideoCreate(channel_id=1, topic="t", kind="lesson", language="en-IN"))
    assert en == {"syllabus": "cbse"}
    te = _lesson_create_extras(VideoCreate(channel_id=1, topic="t", kind="lesson", language="te-IN"))
    assert te == {"syllabus": "ap_ts"}
    v = _lesson_create_extras(VideoCreate(channel_id=1, topic="t", kind="lesson", language="en-IN",
                                          syllabus="ap_ts", voice_model="bulbul:v3", voice_id="ishita"))
    assert v == {"syllabus": "ap_ts", "voice": {"model": "bulbul:v3", "id": "ishita"}}
    nov = _lesson_create_extras(VideoCreate(channel_id=1, topic="t", kind="lesson", voice_model="bulbul:v3", voice_id=""))
    assert "voice" not in nov


def test_voice_pace_is_kept_and_limited():
    from app.services.lesson_slides import clean_voice

    assert clean_voice({"model": "bulbul:v3", "id": "ishita", "pace": 0.85})["pace"] == 0.85
    assert "pace" not in clean_voice({"model": "bulbul:v3", "id": "ishita", "pace": 1.0})
    assert "pace" not in clean_voice({"model": "bulbul:v3", "id": "ishita", "pace": 9})
    assert "pace" not in clean_voice({"model": "bulbul:v3", "id": "ishita", "pace": "fast"})


def test_target_words_follow_minutes_language_and_pace():
    from app.services.lesson_slides import lesson_target_words

    assert lesson_target_words(15, "en-IN") == 2100
    assert lesson_target_words(15, "en-IN", 0.8) == 1680  # slower voice = fewer words for the same minutes
    assert lesson_target_words(10, "te-IN") == 1050
    v = _lesson_create_extras(VideoCreate(channel_id=1, topic="t", kind="lesson", target_minutes=15, voice_pace=0.9,
                                          voice_model="bulbul:v3", voice_id="ishita"))
    assert v["target_minutes"] == 15 and v["voice"]["pace"] == 0.9


def test_spoken_words_and_extra_slides_go_after_last_example():
    from app.services.lesson_slides import insert_extra_slides, spoken_words

    lesson = normalize_lesson({"slides": [
        {"type": "title", "title": "T", "say": "one two", "items": []},
        {"type": "steps", "title": "Ex 1", "say": "", "items": [{"kind": "text", "show": "a", "note": "", "say": "three four five"}]},
        {"type": "points", "title": "Mistakes", "say": "six", "items": []},
        {"type": "summary", "title": "Summary", "say": "seven", "items": []},
    ]})
    assert spoken_words(lesson) == 7
    extra = [{"type": "steps", "title": "Ex 2", "say": "more words here", "items": []}]
    out = insert_extra_slides(lesson, extra)
    assert [s["title"] for s in out["slides"]] == ["T", "Ex 1", "Ex 2", "Mistakes", "Summary"]


def test_examples_scale_with_length():
    from app.services.claude_client import lesson_examples

    assert lesson_examples(400) == "2 to 3" and lesson_examples(2100) == "7 to 9"
