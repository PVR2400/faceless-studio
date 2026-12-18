"""YouTube publish: token crypto, OAuth URL, mocked resumable upload, DB guards."""
import asyncio
import os

import httpx
import pytest

from app.services import token_crypto, youtube_pub


def test_token_crypto_roundtrip():
    enc = token_crypto.encrypt("ya29.secret-token")
    assert enc and "ya29" not in enc
    assert token_crypto.decrypt(enc) == "ya29.secret-token"
    assert token_crypto.encrypt(None) is None
    assert token_crypto.decrypt("garbage") is None


def test_auth_url_and_state(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "client-123.apps.googleusercontent.com")
    url = youtube_pub.auth_url(7)
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert "client-123" in url
    assert "youtube.upload" in url
    assert youtube_pub.parse_state(youtube_pub.make_state(7)) == 7
    # The callback URL is public: unsigned, tampered or expired states are refused.
    assert youtube_pub.parse_state(youtube_pub.make_state(7).split(":")[0] + ":x") is None
    good = youtube_pub.make_state(7)
    assert youtube_pub.parse_state("8" + good[1:]) is None
    assert youtube_pub.parse_state("nonsense") is None
    monkeypatch.setattr(youtube_pub, "STATE_TTL", -10)
    assert youtube_pub.parse_state(youtube_pub.make_state(7)) is None


def test_auth_url_requires_client_id(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "")
    with pytest.raises(RuntimeError, match="GOOGLE_CLIENT_ID"):
        youtube_pub.auth_url(1)


def test_resumable_upload_mocked(tmp_path):
    video = tmp_path / "final.mp4"
    video.write_bytes(b"\x00" * 1000)
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            seen["init_url"] = str(request.url)
            seen["body"] = request.content.decode()
            return httpx.Response(200, headers={"Location": "https://upload.example/session"}, json={})
        seen.setdefault("puts", []).append((request.headers.get("content-range"), len(request.content)))
        return httpx.Response(201, json={"id": "VID123", "kind": "youtube#video"})

    progress = []
    result = asyncio.run(
        youtube_pub.upload_video(
            video,
            "tok123",
            title="Test Title",
            description="desc",
            tags=["a", "b"],
            privacy="unlisted",
            on_progress=lambda s, t: progress.append((s, t)),
            _transport=httpx.MockTransport(handler),
        )
    )
    assert result["id"] == "VID123"
    assert "uploadType=resumable" in seen["init_url"]
    assert "Test Title" in seen["body"]
    assert progress == [(1000, 1000)]


def test_parse_publish_at_rules():
    from datetime import datetime, timedelta, timezone

    now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
    assert youtube_pub.parse_publish_at(None, now=now) is None
    assert youtube_pub.parse_publish_at("", now=now) is None
    ok = youtube_pub.parse_publish_at("2026-12-18T12:30:00Z", now=now)
    assert ok == datetime(2026, 12, 18, 12, 30, tzinfo=timezone.utc)
    # offset normalised to UTC; naive treated as UTC
    ist = youtube_pub.parse_publish_at("2026-12-18T18:00:00+05:30", now=now)
    assert ist == datetime(2026, 12, 18, 12, 30, tzinfo=timezone.utc)
    assert youtube_pub.parse_publish_at("2026-12-18T12:30:00", now=now).tzinfo is not None
    for bad in ("not-a-date", (now + timedelta(minutes=5)).isoformat(),
                (now - timedelta(days=1)).isoformat(), (now + timedelta(days=400)).isoformat()):
        with pytest.raises(ValueError):
            youtube_pub.parse_publish_at(bad, now=now)


def test_upload_with_publish_at_forces_private_and_sets_publish_at(tmp_path):
    import json as _json
    from datetime import datetime, timezone

    video = tmp_path / "final.mp4"
    video.write_bytes(b"\x00" * 10)
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            seen["meta"] = _json.loads(request.content.decode())
            return httpx.Response(200, headers={"Location": "https://upload.example/s"}, json={})
        return httpx.Response(201, json={"id": "SCHED1"})

    asyncio.run(
        youtube_pub.upload_video(
            video, "tok", title="T", privacy="public",
            publish_at=datetime(2026, 12, 18, 12, 30, tzinfo=timezone.utc),
            _transport=httpx.MockTransport(handler),
        )
    )
    st = seen["meta"]["status"]
    assert st["privacyStatus"] == "private"
    assert st["publishAt"] == "2026-12-18T12:30:00.000Z"
    assert st["containsSyntheticMedia"] is True  # disclosure defaults on


def test_upload_synthetic_media_flag_can_be_turned_off(tmp_path):
    import json as _json

    video = tmp_path / "final.mp4"
    video.write_bytes(b"\x00" * 10)
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            seen["meta"] = _json.loads(request.content.decode())
            return httpx.Response(200, headers={"Location": "https://upload.example/s"}, json={})
        return httpx.Response(201, json={"id": "X"})

    asyncio.run(
        youtube_pub.upload_video(
            video, "tok", title="T", contains_synthetic_media=False,
            _transport=httpx.MockTransport(handler),
        )
    )
    assert seen["meta"]["status"]["containsSyntheticMedia"] is False
    assert "publishAt" not in seen["meta"]["status"]


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_publish_guards_and_connections_listing():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    ch = client.post(
        "/channels",
        json={
            "name": "Publish Channel",
            "language": "te-IN",
            "tts_provider": "sarvam",
            "voice_id": "priya",
            "tts_model": "bulbul:v3",
            "style_prompt": "Documentary",
        },
    )
    assert ch.status_code == 201, ch.text
    v = client.post(
        "/videos/manual",
        json={
            "channel_id": ch.json()["id"],
            "title": "Publish Test",
            "script": " ".join(f"Sentence {i} of the narration here." for i in range(30)),
        },
    )
    assert v.status_code == 201, v.text
    vid = v.json()["id"]

    # no final video yet -> 409
    r = client.post(f"/publish/video/{vid}", json={"privacy": "private"})
    assert r.status_code == 409

    # fake a final, still no YouTube connection -> 400
    from app.db import AsyncSessionLocal
    from app.models import Video

    async def set_final():
        async with AsyncSessionLocal() as s:
            video = await s.get(Video, vid)
            video.final_url = "/files/videos/x/final.mp4"
            await s.commit()

    asyncio.run(set_final())
    r2 = client.post(f"/publish/video/{vid}", json={"privacy": "private"})
    assert r2.status_code == 400
    assert "not connected" in r2.json()["detail"]

    # bad privacy rejected; status list empty; connections list works
    r3 = client.post(f"/publish/video/{vid}", json={"privacy": "everywhere"})
    assert r3.status_code == 400
    assert client.get(f"/publish/video/{vid}/status").json() == []
    assert client.get("/publish/connections").status_code == 200


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_publish_duplicate_guard_and_orphan_reconcile():
    import asyncio as _asyncio
    from datetime import datetime, timedelta, timezone

    from fastapi.testclient import TestClient

    from app.main import app
    from app.services import token_crypto

    client = TestClient(app)
    ch = client.post(
        "/channels",
        json={
            "name": "Guard Channel",
            "language": "te-IN",
            "tts_provider": "sarvam",
            "voice_id": "priya",
            "tts_model": "bulbul:v3",
            "style_prompt": "Documentary",
        },
    )
    assert ch.status_code == 201, ch.text
    ch_id = ch.json()["id"]
    v = client.post(
        "/videos/manual",
        json={
            "channel_id": ch_id,
            "title": "Guard Test",
            "script": " ".join(f"Sentence {i} of the narration here." for i in range(30)),
        },
    )
    assert v.status_code == 201, v.text
    vid = v.json()["id"]

    from app.db import AsyncSessionLocal
    from app.models import PlatformConnection, Publication, Video

    async def seed():
        async with AsyncSessionLocal() as s:
            video = await s.get(Video, vid)
            video.final_url = "/files/videos/x/final.mp4"
            conn = PlatformConnection(
                channel_id=ch_id, platform="youtube", external_id="UCtest",
                display_name="TestChan",
                access_token_enc=token_crypto.encrypt("acc"),
                refresh_token_enc=token_crypto.encrypt("ref"),
            )
            s.add(conn)
            await s.commit()

    _asyncio.run(seed())

    r1 = client.post(f"/publish/video/{vid}", json={"privacy": "private"})
    assert r1.status_code == 202, r1.text
    pub_id = r1.json()["publication_id"]

    # second active publish is rejected (no duplicate jobs/rows)
    r2 = client.post(f"/publish/video/{vid}", json={"privacy": "private"})
    assert r2.status_code == 409

    # age the publication -> status endpoint reconciles it as orphaned
    async def age_pub():
        async with AsyncSessionLocal() as s:
            pub = await s.get(Publication, pub_id)
            pub.updated_at = datetime.now(timezone.utc) - timedelta(hours=2)
            await s.commit()

    _asyncio.run(age_pub())
    rows = client.get(f"/publish/video/{vid}/status").json()
    mine = [r for r in rows if r["id"] == pub_id][0]
    assert mine["status"] == "failed"
    assert "Orphaned" in (mine["error"] or "")


def test_sanitize_tags_caps_total_at_500():
    from app.services.youtube_pub import sanitize_tags

    out = sanitize_tags(["x" * 120, "  hello   world ", "a,b", "", None, "ok"])
    assert all(len(t) <= 100 for t in out)
    assert sum(len(t) + 2 for t in out) <= 500
    assert "hello world" in out
    assert "a b" in out  # comma inside a tag becomes a space
    # the exact production failure shape: many long tags totalling >500
    many = [f"tag-{i}-" + "y" * 30 for i in range(22)]
    trimmed = sanitize_tags(many)
    assert sum(len(t) + 2 for t in trimmed) <= 500
    assert len(trimmed) < len(many)


def test_upload_sanitizes_metadata(tmp_path):
    video = tmp_path / "final.mp4"
    video.write_bytes(b"\x00" * 100)
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            captured["body"] = request.content.decode()
            return httpx.Response(200, headers={"Location": "https://upload.example/s"}, json={})
        return httpx.Response(201, json={"id": "VIDX"})

    import json as _json

    asyncio.run(
        youtube_pub.upload_video(
            video, "tok",
            title="T" * 150,
            description="d" * 9000,
            tags=["z" * 200] * 10,
            privacy="private",
            made_for_kids=True,
            language="te",
            _transport=httpx.MockTransport(handler),
        )
    )
    body = _json.loads(captured["body"])
    assert len(body["snippet"]["title"]) <= 100
    assert len(body["snippet"]["description"]) <= 5000
    assert sum(len(t) + 2 for t in body["snippet"]["tags"]) <= 500
    assert body["status"]["madeForKids"] is True
    assert body["snippet"]["defaultLanguage"] == "te"


def test_openai_retired_model_mapping():
    from app.services.openai_images import resolve_model

    assert resolve_model("gpt-image-1-mini") == "gpt-image-2.6-flare"
    assert resolve_model("gpt-image-1") == "gpt-image-2.5-sunburst"
    assert resolve_model("dall-e-3") == "gpt-image-2.6-flare"
    assert resolve_model("gpt-image-2.6-flare") == "gpt-image-2.6-flare"
    assert resolve_model("") == "gpt-image-2.6-flare"
    assert resolve_model(None) == "gpt-image-2.6-flare"


def test_resolve_thumbnail_choice_defaults():
    from app.workers.publish_job import _resolve_thumbnail_choice

    assert _resolve_thumbnail_choice(None, True) == "generated"
    assert _resolve_thumbnail_choice("", True) == "generated"
    assert _resolve_thumbnail_choice("generated", True) == "generated"
    assert _resolve_thumbnail_choice("generated", False) == "firstscene"
    assert _resolve_thumbnail_choice("none", True) == "none"  # explicit choice honored
    assert _resolve_thumbnail_choice("firstscene", False) == "firstscene"
    assert _resolve_thumbnail_choice("bogus", True) == "generated"


def test_resumable_upload_honors_server_range_and_finalizes(tmp_path):
    """308 with a Range ack must resume from Google's acknowledged offset,
    then finalize with the empty */total PUT."""
    video = tmp_path / "final.mp4"
    payload = b"\x00" * 1000
    video.write_bytes(payload)
    puts = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, headers={"Location": "https://upload.example/s"}, json={})
        rng = request.headers.get("Content-Range", "")
        puts.append((rng, len(request.content)))
        if rng.startswith("bytes */"):
            return httpx.Response(201, json={"id": "VIDOK"})
        if rng.startswith("bytes 0-999/"):
            # acknowledge only the first 500 bytes
            return httpx.Response(308, headers={"Range": "bytes=0-499"})
        return httpx.Response(308, headers={"Range": "bytes=0-999"})

    result = asyncio.run(
        youtube_pub.upload_video(
            video, "tok", title="T", _transport=httpx.MockTransport(handler)
        )
    )
    assert result["id"] == "VIDOK"
    assert puts[0][0] == "bytes 0-999/1000"
    assert puts[1][0] == "bytes 500-999/1000"  # resumed at acknowledged offset
    assert puts[-1][0] == "bytes */1000"  # finalize handshake


def test_find_recent_upload_matches_title_or_unique_window():
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    items = [
        {"snippet": {"title": "Other Video", "resourceId": {"videoId": "VOTHER"}},
         "contentDetails": {"videoId": "VOTHER", "videoPublishedAt": now.isoformat().replace("+00:00", "Z")}},
        {"snippet": {"title": "My Title", "resourceId": {"videoId": "VMINE"}},
         "contentDetails": {"videoId": "VMINE", "videoPublishedAt": (now - timedelta(days=30)).isoformat().replace("+00:00", "Z")}},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/channels"):
            return httpx.Response(200, json={"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UPL1"}}}]})
        return httpx.Response(200, json={"items": items})

    transport = httpx.MockTransport(handler)
    found = asyncio.run(
        youtube_pub.find_recent_upload("tok", "My Title", since=now - timedelta(minutes=10), _transport=transport)
    )
    assert found and found["id"] == "VMINE"  # exact title wins regardless of age
    found2 = asyncio.run(
        youtube_pub.find_recent_upload("tok", "No Such Title", since=now - timedelta(minutes=10), _transport=transport)
    )
    assert found2 and found2["id"] == "VOTHER"  # unique in-window fallback


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_status_reconciles_stuck_upload_to_youtube(monkeypatch):
    """A publication stuck in 'uploading' whose video actually landed on
    YouTube gets linked (done + url) and its job marked done."""
    import asyncio as _asyncio
    from datetime import datetime, timedelta, timezone

    from fastapi.testclient import TestClient

    from app.main import app
    from app.services import token_crypto
    import app.routers.publish as publish_router

    async def fake_find(access_token, expected_title, since=None, _transport=None):
        return {"id": "VIDREC1", "title": expected_title, "published_at": None}

    monkeypatch.setattr(publish_router.youtube_pub, "find_recent_upload", fake_find)

    client = TestClient(app)
    ch = client.post(
        "/channels",
        json={
            "name": "Reconcile Channel",
            "language": "te-IN",
            "tts_provider": "sarvam",
            "voice_id": "priya",
            "tts_model": "bulbul:v3",
            "style_prompt": "Documentary",
        },
    )
    assert ch.status_code == 201, ch.text
    ch_id = ch.json()["id"]
    v = client.post(
        "/videos/manual",
        json={
            "channel_id": ch_id,
            "title": "Reconcile Test",
            "script": " ".join(f"Sentence {i} of the narration here." for i in range(30)),
        },
    )
    assert v.status_code == 201, v.text
    vid = v.json()["id"]

    from app.db import AsyncSessionLocal
    from app.models import Job, PlatformConnection, Publication

    async def seed():
        async with AsyncSessionLocal() as s:
            conn = PlatformConnection(
                channel_id=ch_id, platform="youtube", external_id="UCtest",
                display_name="TestChan",
                access_token_enc=token_crypto.encrypt("acc"),
                refresh_token_enc=token_crypto.encrypt("ref"),
                token_expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            )
            s.add(conn)
            await s.commit()
            await s.refresh(conn)
            job = Job(video_id=vid, type="publish", status="running", attempts=1, progress=89)
            s.add(job)
            await s.commit()
            await s.refresh(job)
            pub = Publication(
                video_id=vid, connection_id=conn.id, platform="youtube",
                asset_kind="video", privacy="private", status="uploading",
                job_id=job.id,
                updated_at=datetime.now(timezone.utc) - timedelta(minutes=30),
            )
            s.add(pub)
            await s.commit()
            return pub.id, job.id

    pub_id, job_id = _asyncio.run(seed())
    rows = client.get(f"/publish/video/{vid}/status").json()
    mine = [r for r in rows if r["id"] == pub_id][0]
    assert mine["status"] == "done"
    assert mine["url"] == "https://youtu.be/VIDREC1"
    assert mine["external_id"] == "VIDREC1"
    job = client.get(f"/jobs/{job_id}").json()
    assert job["status"] == "done" and job["progress"] == 100
