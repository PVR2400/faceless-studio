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
