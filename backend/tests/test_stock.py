"""Stock search helpers (unit, no network)."""
from app.services.stock import derive_query, query_variants


def test_derive_query_strips_stopwords_and_caps_length():
    q = derive_query(
        "Cinematic low-angle shot of an Indian PSLV rocket on the launch pad "
        "at dawn, glowing orange sky, light mist, photorealistic"
    )
    assert "rocket" in q
    assert len(q.split()) <= 6
    assert "cinematic" not in q and "photorealistic" not in q


def test_derive_query_fallback_for_empty():
    assert derive_query("") == ""


def test_query_variants_degrade_progressively():
    assert query_variants("one two three four five six") == [
        "one two three four five six",
        "one two three four",
        "one two three",
        "one two",
    ]
    assert query_variants("rocket launch") == ["rocket launch"]
    assert query_variants("rocket") == ["rocket"]
