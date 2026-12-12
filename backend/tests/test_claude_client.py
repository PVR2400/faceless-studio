"""Claude structured-output extraction (unit, mocked responses)."""
import json
from types import SimpleNamespace

import pytest

from app.services.claude_client import ScriptResult, _extract_parsed

PAYLOAD = {
    "title": "T",
    "description": "D",
    "tags": ["a"],
    "scenes": [
        {"narration": "n1", "visual_prompt": "p1", "motion": "zoom_in"},
        {"narration": "n2", "visual_prompt": "p2", "motion": "spin"},
    ],
}


def test_extract_parsed_output_model():
    r = _extract_parsed(
        SimpleNamespace(content=[], parsed_output=ScriptResult.model_validate(PAYLOAD))
    )
    assert r.title == "T"


def test_extract_block_dict_and_motion_normalization():
    r = _extract_parsed(SimpleNamespace(content=[SimpleNamespace(parsed_output=PAYLOAD)]))
    assert r.scenes[0].motion == "zoom_in"
    # Unknown motion values are normalized when generate_script post-processes;
    # the schema itself keeps the raw string.
    assert r.scenes[1].motion == "spin"


def test_extract_raw_json_fallback():
    r = _extract_parsed(SimpleNamespace(content=[SimpleNamespace(text=json.dumps(PAYLOAD))]))
    assert r.tags == ["a"] and len(r.scenes) == 2


def test_extract_empty_raises():
    with pytest.raises(ValueError):
        _extract_parsed(SimpleNamespace(content=[SimpleNamespace(text="")]))
