import io
import json
from types import SimpleNamespace

from PIL import Image

from app.services import series as S
from app.services.lesson_slides import normalize_lesson
from app.workers.autochain import NEXT, wants_chain

SPEC = {
    "title": "Godavari Bungalow", "tagline": "Every night, a new guest.", "logline": "A family moves into an old house.",
    "setting": "Rajahmundry", "season_arc": "...", "poster_prompt": "old bungalow at night",
    "characters": [
        {"name": "Ravi", "role": "hero", "gender": "male", "age": 28, "look": "tall"},
        {"name": "Sita", "role": "heroine", "gender": "female", "age": 25, "look": "long hair"},
        {"name": "Bhairava", "role": "villain", "gender": "male", "age": 45, "look": "scar"},
        {"name": "Chinni", "role": "kid", "gender": "female", "age": 9, "look": "pigtails"},
        {"name": "Ravi", "role": "comic", "gender": "male", "age": 30, "look": "round"},
    ],
    "episodes": [{"episode": i, "title": f"T{i}", "plot": "p", "cliffhanger": "c"} for i in range(1, 9)],
}

SCRIPT = {
    "title": "The first night", "cold_open": "Last night something moved in the bungalow...", "thumb_text": "WHO IS THERE?",
    "scenes": [
        {"place": "Bungalow hall", "place_prompt": "dark old hall", "lines": [
            {"char": "ravi", "emotion": "calm", "say": "Sita, did you hear that?"},
            {"char": "Sita", "emotion": "scared", "say": "Yes... it came from upstairs."},
            {"char": "narrator", "emotion": "serious", "say": "A door creaked."},
            {"char": "ravi", "emotion": "shout", "say": "Who is there?"},
            {"char": "unknown person", "emotion": "weird-emotion", "say": "  "},
        ]},
        {"place": "Bungalow hall", "lines": [{"char": "bhairava", "emotion": "laugh", "say": "Ha ha ha!"}]},
        {"place": "Empty", "lines": []},
    ],
}


def _bible(lang="te-IN"):
    return S.bible_from_spec(SPEC, lang, ["Horror comedy"])


def test_bible_ids_voices_and_week():
    b = _bible()
    ids = [c["id"] for c in b["characters"]]
    assert ids[0] == "ravi" and "ravi2" in ids and len(set(ids)) == len(ids)
    voices = [c["voice"]["id"] for c in b["characters"]]
    assert len(set(voices)) == len(voices), voices
    kid = S.find_char(b, "chinni")
    assert kid["voice"]["id"] == "suhani"
    villain = S.find_char(b, "bhairava")
    assert villain["voice"]["id"] in ("varun", "kabir")
    assert len(b["weeks"]) == 1 and len(b["weeks"][0]) == S.EPISODES_PER_WEEK
    assert S.episode_plan(b, 3)["title"] == "T3" and S.episode_plan(b, 7) is None


def test_assign_voices_keeps_chosen():
    chars = [{"id": "a", "gender": "male", "age": 30, "voice": {"model": "bulbul:v3", "id": "shubh"}},
             {"id": "b", "gender": "male", "age": 30}]
    S.assign_voices(chars, "en-IN")
    assert chars[0]["voice"]["id"] == "shubh" and chars[1]["voice"]["id"] != "shubh"


def test_voice_options_cover_assigned():
    for lang in ("te-IN", "en-IN"):
        opts = {o["id"] for o in S.voice_options(lang)}
        for c in _bible(lang)["characters"]:
            assert c["voice"]["id"] in opts


def test_mood_and_pace():
    assert S.mood_of("shout") == "angry" and S.mood_of("laugh") == "happy"
    assert S.mood_of("scared") == "upset" and S.mood_of("nonsense") == "calm"
    assert S.pace_of("shout") > 1.0 > S.pace_of("sad")
    assert S.pace_of("romantic") < 1.0 < S.pace_of("angry")
    assert S.pace_of(None) == 1.0


def test_story_lesson_units_and_voices():
    b = _bible()
    b["places"] = {"Bungalow hall": "/files/series/1/places/hall.png"}
    lesson = S.story_lesson(b, SCRIPT, 1, "te-IN", 1)
    sl = lesson["slides"]
    assert sl[0]["type"] == "title" and sl[0]["say"].startswith("Last night")
    assert len(sl) == 3  # title + 2 scenes (empty scene dropped)
    first = sl[1]["items"]
    assert [i["char"] for i in first] == ["ravi", "sita", "narrator", "ravi"]  # blank line dropped, name → id
    assert first[1]["emotion"] == "scared"
    assert sl[1]["bg_url"].endswith("hall.png") and sl[1]["bg"] == "dark old hall"
    assert sl[-1]["items"][-1]["say"] == S.END_LINE["te"]

    norm = normalize_lesson({**lesson, "auto_make": True, "pause": "short"})
    assert norm["format"] == "story" and norm["auto_make"] is True and norm["series_id"] == 1
    assert norm["slides"][1]["items"][1]["char"] == "sita"
    assert norm["slides"][1]["items"][1]["emotion"] == "scared"
    assert norm["slides"][1].get("bg_url", "").endswith("hall.png")

    units = S.story_units(norm)
    assert units[0]["char"] == S.NARRATOR and units[0]["slide"] == 0
    assert len(units) == 1 + 4 + 2
    v = S.unit_voice(b, units[1], "te-IN")
    assert v["id"] == S.find_char(b, "ravi")["voice"]["id"]
    nv = S.unit_voice(b, units[3], "te-IN")
    assert nv["id"] == S.narrator_voice("te-IN")["id"]
    shout = S.unit_voice(b, units[4], "te-IN")
    assert shout["pace"] == S.pace_of("shout")


def test_scene_pair_and_sides():
    lesson = S.story_lesson(_bible(), SCRIPT, 1, "te-IN", 1)
    assert S.scene_pair(lesson, 1, 1) == ("ravi", "sita")  # nobody before → next speaker
    assert S.scene_pair(lesson, 1, 2) == ("sita", "ravi")
    assert S.scene_pair(lesson, 1, 3) == (None, "sita")  # narrator line
    assert S.scene_pair(lesson, 1, 99) == (None, None)
    assert S.side_of(lesson, 1, "ravi") == "left" and S.side_of(lesson, 1, "sita") == "right"


def _png(color):
    out = io.BytesIO()
    Image.new("RGB", (832, 1040), color).save(out, "PNG")
    return out.getvalue()


def test_overlay_and_thumbnail_render():
    b = _bible("en-IN")
    lesson = normalize_lesson(S.story_lesson(b, SCRIPT, 2, "en-IN", 1))
    portraits = {"ravi:calm": _png((200, 50, 50)), "ravi:angry": _png((250, 0, 0)), "sita:calm": _png((50, 50, 200))}
    for si, rv in ((0, 0), (1, 1), (1, 3), (1, 4), (2, 1)):
        img = Image.open(io.BytesIO(S.story_overlay_png(b, lesson, si, rv, portraits, "en-IN")))
        assert img.size == (1920, 1080) and img.mode == "RGBA"
    # speaking line: the speaker's portrait is drawn (opaque pixels on the left)
    img = Image.open(io.BytesIO(S.story_overlay_png(b, lesson, 1, 4, portraits, "en-IN")))
    assert img.getpixel((290, 430))[3] == 255
    th = Image.open(io.BytesIO(S.episode_thumbnail(b, lesson, _png((10, 10, 10)), portraits, "en-IN")))
    assert th.size == (1280, 720)
    mv = Image.open(io.BytesIO(S.episode_thumbnail(b, lesson, None, {}, "te-IN", movie=True)))
    assert mv.size == (1280, 720)


def test_movie_chapters():
    txt = S.movie_chapters([(1, "Start", 1081.4), (2, "", 1000), (3, "End", 900)], "en-IN")
    lines = txt.splitlines()
    assert lines[0].startswith("0:00 Episode 1 — Start")
    assert lines[1].startswith("18:01 Episode 2") and "—" not in lines[1]
    assert lines[2].startswith("34:41 Episode 3")


def test_autochain_only_for_auto_made_lessons():
    mk = lambda kind, lesson: SimpleNamespace(kind=kind, lesson=json.dumps(lesson) if lesson is not None else None)
    assert wants_chain(mk("lesson", {"format": "story", "auto_make": True}))
    assert not wants_chain(mk("lesson", {"format": "story"}))
    assert not wants_chain(mk("lesson", {"auto_make": "yes"}))
    assert not wants_chain(mk("video", {"auto_make": True}))
    assert not wants_chain(mk("lesson", None)) and not wants_chain(None)
    assert NEXT == {"script": "voice", "voice": "slides", "slides": "render"}


def test_scene_range_scales_with_length():
    assert S.scene_range(2) == (2, 4)
    assert S.scene_range(5) == (3, 5)
    lo, hi = S.scene_range(15)
    assert 8 <= lo < hi <= 18
    assert S.scene_range(30)[1] == 18


def test_episode_prompt_short_format():
    from app.services.claude_client import episode_system

    short = episode_system("te-IN", 3, 320)
    assert "SHORT FORMAT" in short and "2 to 4 scenes" in short and "AT LEAST 320" in short
    long = episode_system("en-IN", 18, 2500)
    assert "SHORT FORMAT" not in long and "{" not in long.replace("{}", "")
