"""Facts library: series, Part numbers, no repeated facts, per-fact seconds, recent mode."""
import json
from types import SimpleNamespace

from app.routers.videos import _lesson_create_extras
from app.schemas import VideoCreate
from app.services.claude_client import facts_request, facts_system
from app.services.facts_library import (covered_headlines, fact_headlines, facts_entry, next_part, series_key,
                                        summarize)
from app.services.lesson_slides import normalize_lesson


def _video(i, topic, lang="te-IN", part=None, heads=("A", "B")):
    lesson = {"format": "facts", "language": lang, "series": series_key(topic), "slides": [
        {"type": "title", "title": "T", "items": []},
        *[{"type": "points", "title": f"#{len(heads) - k} · {h}", "items": []} for k, h in enumerate(heads)],
    ]}
    if part:
        lesson["part"] = part
    return SimpleNamespace(id=i, kind="lesson", lesson=json.dumps(lesson), topic=topic, title=f"v{i}",
                           status="rendered", created_at=None)


def test_series_key_ignores_case_and_punctuation():
    assert series_key("Human body facts!") == series_key("  human   BODY facts ") == "human body facts"
    assert series_key("మన Body రహస్యాలు!") == "మన body రహస్యాలు"  # Telugu vowel signs kept


def test_headlines_strip_numbers():
    lesson = {"slides": [{"type": "points", "title": "#7 · Venus spins backwards"},
                         {"type": "points", "title": "#1: Neutron stars"},
                         {"type": "summary", "title": "Quick recap"}]}
    assert fact_headlines(lesson) == ["Venus spins backwards", "Neutron stars"]


def test_library_parts_and_covered():
    entries = [e for e in (facts_entry(v) for v in [
        _video(1, "Human body facts", part=1, heads=("Bones", "Heart")),
        _video(2, "Human Body facts!", part=2, heads=("Skin", "bones")),
        _video(3, "Space facts", lang="en-IN", heads=("Venus",)),
        SimpleNamespace(id=4, kind="lesson", lesson=json.dumps({"slides": []}), topic="x", title="", status="",
                        created_at=None),
    ]) if e]
    assert len(entries) == 3
    assert next_part(entries, "human body facts", "te") == 3
    assert next_part(entries, "human body facts", "en") == 1
    assert next_part(entries, "Ocean facts", "te") == 1
    assert covered_headlines(entries, "te") == ["Skin", "bones", "Heart"]  # newest first, de-duplicated
    assert covered_headlines(entries, "te", exclude_id=2) == ["Bones", "Heart"]
    body = next(g for g in summarize(entries) if g["series"] == "human body facts")
    assert body["videos"] == 2 and body["facts"] == 4 and body["next_part"] == 3


def test_request_carries_part_covered_and_research():
    msg = facts_request("Space facts", 7, covered=["Venus spins backwards"], part=3,
                        research="EVENT 1: X\nSOURCE: https://example.org")
    assert '"| Part 3"' in msg and "- Venus spins backwards" in msg and "RECENT EVENTS MODE" in msg
    plain = facts_request("Space facts", 7)
    assert "Part" not in plain and "RECENT" not in plain and "Already covered" not in plain


def test_fact_seconds_reach_prompt_and_lesson():
    assert "about 150 seconds" in facts_system("te-IN", 6, 2000, 150)
    p = VideoCreate(channel_id=1, topic="x", kind="lesson", lesson_format="facts", fact_seconds=999, recent=True)
    extra = _lesson_create_extras(p)
    assert extra["fact_seconds"] == 240 and extra["recent"] is True
    lesson = normalize_lesson({**extra, "series": "x", "part": 2, "slides": []})
    assert lesson["fact_seconds"] == 240 and lesson["recent"] is True and lesson["part"] == 2
