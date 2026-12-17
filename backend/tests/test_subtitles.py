"""Script-aligned subtitles: chunking, wrapping, timeline, SRT format, captions upload."""
import asyncio
import json
import re

import httpx

from app.services import subtitles as st
from app.services import youtube_pub


def test_tail_matches_renderer():
    from app.render.assemble import TAIL

    assert st.TAIL == TAIL


def test_split_cues_sentence_first_and_limits():
    text = "First short sentence. Second one here! " + ("word " * 60).strip() + "."
    cues = st.split_cues(text)
    assert cues[0] == "First short sentence."
    assert cues[1] == "Second one here!"
    assert all(len(c) <= st.CUE_CHARS for c in cues)
    assert " ".join(cues).split() == text.split()  # no words lost or reordered


def test_split_cues_telugu_keeps_text_exact():
    te = "ఇస్రో 1969లో స్థాపించబడింది. చంద్రయాన్-3 చంద్రుని దక్షిణ ధ్రువం దగ్గర దిగింది, ఇది చరిత్ర సృష్టించింది."
    cues = st.split_cues(te)
    assert len(cues) >= 2
    assert " ".join(cues).split() == te.split()
    assert all(len(c) <= st.CUE_CHARS for c in cues)


def test_wrap_lines_two_balanced_lines():
    cue = "This is a fairly long caption line that needs wrapping into two"
    wrapped = st.wrap_lines(cue)
    lines = wrapped.split("\n")
    assert len(lines) == 2
    assert all(len(l) <= st.LINE_CHARS for l in lines)
    assert st.wrap_lines("short") == "short"


def test_build_cues_follow_scene_timeline():
    scenes = [("One. Two.", 4.0), ("", 2.0), ("Three.", 3.0)]
    cues = st.build_cues(scenes)
    # scene 1 spans 0..4.0, empty scene 2 adds 2.0 + tail, scene 3 starts after both tails
    assert cues[0][0] == 0.0
    assert abs(cues[1][1] - 4.0) < 1e-6           # last cue of scene ends at voice end
    start3 = 4.0 + st.TAIL + 2.0 + st.TAIL
    assert abs(cues[2][0] - start3) < 1e-6
    assert abs(cues[2][1] - (start3 + 3.0)) < 1e-6
    # monotonic, non-overlapping
    for a, b in zip(cues, cues[1:]):
        assert a[1] <= b[0] + 1e-9 and a[0] < a[1]


def test_build_srt_format():
    srt = st.build_srt([("Hello world. Second sentence.", 3.0)])
    blocks = srt.strip().split("\n\n")
    assert len(blocks) == 2
    first = blocks[0].split("\n")
    assert first[0] == "1"
    assert re.fullmatch(r"\d{2}:\d{2}:\d{2},\d{3} --> \d{2}:\d{2}:\d{2},\d{3}", first[1])
    assert first[2] == "Hello world."
    assert st.build_srt([("", 3.0)]) == ""


def test_build_ass_matches_cues_and_escapes():
    scenes = [("Line {one} with a \\ slash. Second sentence here.", 3.0)]
    ass = st.build_ass(scenes, "Noto Sans Telugu")
    assert "PlayResY: 1080" in ass
    assert "Style: Default,Noto Sans Telugu,56," in ass
    dialogues = [l for l in ass.splitlines() if l.startswith("Dialogue:")]
    assert len(dialogues) == len(st.build_cues(scenes)) == 2
    assert dialogues[0].startswith("Dialogue: 0,0:00:00.00,")
    assert "{" not in dialogues[0].split(",,", 1)[1] and "\\ " not in dialogues[0]
    assert st.build_ass([("", 2.0)], "Noto Sans") == ""


def test_font_for_language():
    assert st.font_for_language("te-IN") == "Noto Sans Telugu"
    assert st.font_for_language("en-US") == "Noto Sans"
    assert st.font_for_language(None) == "Noto Sans"


def test_captions_scope_detection():
    assert youtube_pub.CAPTIONS_SCOPE in youtube_pub.SCOPES
    assert youtube_pub.has_captions_scope(
        "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.force-ssl"
    )
    assert not youtube_pub.has_captions_scope("https://www.googleapis.com/auth/youtube.upload")
    assert not youtube_pub.has_captions_scope(None)


def test_upload_caption_multipart():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["ctype"] = request.headers.get("content-type")
        seen["body"] = request.content
        return httpx.Response(200, json={"id": "CAP1"})

    srt = st.build_srt([("నమస్కారం. Hello.", 2.0)]).encode("utf-8")
    res = asyncio.run(
        youtube_pub.upload_caption(
            "VID1", "tok", srt, language="te", _transport=httpx.MockTransport(handler)
        )
    )
    assert res["id"] == "CAP1"
    assert "uploadType=multipart" in seen["url"] and "part=snippet" in seen["url"]
    boundary = seen["ctype"].split("boundary=")[1]
    parts = seen["body"].split(f"--{boundary}".encode())
    meta = json.loads(parts[1].split(b"\r\n\r\n", 1)[1].strip())
    assert meta["snippet"]["videoId"] == "VID1" and meta["snippet"]["language"] == "te"
    assert srt in seen["body"]
