"""Visual prompt builder: topic anchor + channel style lock consistency."""
import os

import pytest

from app.services.visual_prompt import (
    DEFAULT_VISUAL_STYLE,
    build_visual_prompt,
    estimate_duration_seconds,
    narration_chunks,
    plan_sub_visuals,
)


def test_anchor_style_and_default_all_present():
    out = build_visual_prompt(
        "pilgrims climbing ancient stone steps",
        topic_anchor="How Tirumala Ghat Road Was Built",
        channel_style="sepia-toned historical reenactment, muted earthy palette",
    )
    assert out.startswith("Scene from a documentary about How Tirumala Ghat Road Was Built.")
    assert "pilgrims climbing ancient stone steps" in out
    assert "sepia-toned historical reenactment" in out
    assert DEFAULT_VISUAL_STYLE.split(",")[0] in out
    assert "no watermark" in out


def test_every_scene_shares_anchor_and_style_suffix():
    a = build_visual_prompt("Scene one moment", topic_anchor="Topic X", channel_style="STYLELOCK")
    b = build_visual_prompt("Totally different scene two", topic_anchor="Topic X", channel_style="STYLELOCK")
    for token in ("Topic X", "STYLELOCK", "photorealistic cinematic documentary still"):
        assert token in a and token in b


def test_channel_style_takes_precedence_over_image_desc():
    out = build_visual_prompt(
        "base",
        channel_style="EXPLICIT_STYLE",
        style_image_desc="REFERENCE_DESC_SHOULD_NOT_APPEAR when explicit set " * 3,
    )
    assert "EXPLICIT_STYLE" in out
    assert "REFERENCE_DESC_SHOULD_NOT_APPEAR" not in out


def test_image_desc_used_when_no_channel_style():
    out = build_visual_prompt("base", style_image_desc="warm vintage tones from reference")
    assert "warm vintage tones from reference" in out


def test_defaults_without_anchor_or_style():
    out = build_visual_prompt("just a rocky hill road at dawn")
    assert out.startswith("just a rocky hill road at dawn.")
    assert "documentary about" not in out
    assert out.endswith("no logo.")


def test_long_inputs_capped():
    out = build_visual_prompt("base", topic_anchor="word " * 200, channel_style="style " * 500)
    assert len(out) < 1600


def test_plan_sub_visuals_beats_every_segment():
    narration = " ".join(f"word{i}" for i in range(64))  # ~16s at 130wpm, 4 words x16
    plans = plan_sub_visuals("stone ghat road", narration, 16.0, segment_seconds=5.0)
    assert len(plans) == 4  # ceil(16/5)
    assert [p["words"] for p in plans] == [16, 16, 16, 16]
    assert " ".join(p["narration"] for p in plans) == narration
    assert plans[0]["prompt"].startswith("wide establishing shot")
    assert plans[1]["shot"] != plans[0]["shot"]


def test_plan_sub_visuals_caps_and_single():
    assert len(plan_sub_visuals("x", "some narration words here", 4.0, 5.0)) == 1
    many = plan_sub_visuals("x", "word " * 500, 300.0, 5.0)
    assert len(many) == 8  # max_shots cap protects cost


def test_estimate_duration_from_words():
    narration = " ".join(["word"] * 130)
    assert estimate_duration_seconds(narration, None) == pytest.approx(59.9, abs=0.5)
    assert estimate_duration_seconds(narration, 12.5) == 12.5


def test_narration_chunks_balanced():
    chunks = narration_chunks("a b c d e f g h", 3)
    assert [len(c.split()) for c in chunks] == [3, 3, 2]


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_channel_visual_style_patch_persists():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    ch = client.post(
        "/channels",
        json={
            "name": "Visual Style Channel",
            "language": "te-IN",
            "tts_provider": "sarvam",
            "voice_id": "priya",
            "tts_model": "bulbul:v3",
            "style_prompt": "Documentary",
        },
    )
    assert ch.status_code == 201, ch.text
    cid = ch.json()["id"]
    assert not ch.json().get("visual_style_prompt")

    r = client.patch(
        f"/channels/{cid}",
        json={"visual_style_prompt": "sepia-toned photorealistic reenactment, film grain"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["visual_style_prompt"].startswith("sepia-toned")

    got = [c for c in client.get("/channels").json() if c["id"] == cid][0]
    assert got["visual_style_prompt"].startswith("sepia-toned")

    # Clearing with null works
    r2 = client.patch(f"/channels/{cid}", json={"visual_style_prompt": None})
    assert r2.status_code == 200 and not r2.json().get("visual_style_prompt")

    # Visual segment seconds persists too
    r3 = client.patch(f"/channels/{cid}", json={"visual_segment_seconds": 4})
    assert r3.status_code == 200 and r3.json()["visual_segment_seconds"] == 4
