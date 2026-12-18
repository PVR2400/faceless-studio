"""Deleting a video removes its stored files (videos/{id}/ only)."""
import pytest

from app.storage import LocalStorage, R2Storage


def test_local_delete_prefix_only_removes_that_video(tmp_path):
    st = LocalStorage(str(tmp_path / "store"))
    st.put_bytes("videos/1/final.mp4", b"a")
    st.put_bytes("videos/1/scenes/3/visual.png", b"b")
    st.put_bytes("videos/12/final.mp4", b"c")  # must survive: id prefix overlap
    st.put_bytes("channels/1/music.mp3", b"d")  # shared channel file stays

    assert st.delete_prefix("videos/1/") == 2
    assert not st.exists("videos/1/final.mp4")
    assert st.exists("videos/12/final.mp4")
    assert st.exists("channels/1/music.mp3")
    assert st.delete_prefix("videos/999/") == 0  # nothing stored -> no error


@pytest.mark.parametrize("bad", ["videos/1", "", "/", "../outside/"])
def test_local_delete_prefix_rejects_unsafe(tmp_path, bad):
    st = LocalStorage(str(tmp_path / "store"))
    with pytest.raises(ValueError):
        st.delete_prefix(bad)


def test_list_subfolders_and_find_orphans(tmp_path):
    from app.cleanup_orphans import find_orphans

    st = LocalStorage(str(tmp_path / "store"))
    for key in ("videos/1/a.mp4", "videos/5/b.png", "videos/12/c.wav", "videos/tmp/x"):
        st.put_bytes(key, b"x")
    folders = st.list_subfolders("videos/")
    assert folders == ["1", "12", "5", "tmp"]
    # 1 and 12 are live; 5 was deleted; non-numeric folders are never touched
    assert find_orphans(folders, {1, 12}) == [5]
    assert st.list_subfolders("missing/") == []


def test_cleanup_dry_run_deletes_nothing_and_apply_removes_orphans(tmp_path, monkeypatch, capsys):
    import asyncio

    import app.cleanup_orphans as co

    st = LocalStorage(str(tmp_path / "store"))
    st.put_bytes("videos/1/keep.mp4", b"x")
    st.put_bytes("videos/9/gone.mp4", b"x")
    st.put_bytes("channels/1/music.mp3", b"x")
    monkeypatch.setattr(co, "get_storage", lambda: st)

    async def live_ids():
        return {1}

    monkeypatch.setattr(co, "_video_ids", live_ids)

    assert asyncio.run(co.main([])) == 0
    assert st.exists("videos/9/gone.mp4")  # dry run
    assert "ids [9]" in capsys.readouterr().out

    assert asyncio.run(co.main(["--apply"])) == 0
    assert not st.exists("videos/9/gone.mp4")
    assert st.exists("videos/1/keep.mp4") and st.exists("channels/1/music.mp3")


def test_cleanup_refuses_apply_on_empty_database(tmp_path, monkeypatch):
    import asyncio

    import app.cleanup_orphans as co

    st = LocalStorage(str(tmp_path / "store"))
    st.put_bytes("videos/3/a.mp4", b"x")
    monkeypatch.setattr(co, "get_storage", lambda: st)

    async def none():
        return set()

    monkeypatch.setattr(co, "_video_ids", none)
    assert asyncio.run(co.main(["--apply"])) == 2
    assert st.exists("videos/3/a.mp4")


def test_r2_list_subfolders_uses_delimiter(monkeypatch):
    class FakePaginator:
        def paginate(self, Bucket, Prefix, Delimiter):
            assert (Prefix, Delimiter) == ("videos/", "/")
            yield {"CommonPrefixes": [{"Prefix": "videos/2/"}, {"Prefix": "videos/10/"}]}
            yield {"CommonPrefixes": [{"Prefix": "videos/3/"}]}

    class FakeClient:
        def get_paginator(self, name):
            return FakePaginator()

    st = R2Storage("https://example.invalid", "k", "s", "bucket")
    monkeypatch.setattr(st, "_client", lambda: FakeClient())
    assert st.list_subfolders("videos/") == ["10", "2", "3"]


def test_r2_delete_prefix_batches_listed_keys(monkeypatch):
    calls = {"deleted": []}

    class FakePaginator:
        def paginate(self, Bucket, Prefix):
            assert Prefix == "videos/7/"
            yield {"Contents": [{"Key": f"videos/7/f{i}"} for i in range(1000)]}
            yield {"Contents": [{"Key": "videos/7/last"}]}
            yield {}  # empty page

    class FakeClient:
        def get_paginator(self, name):
            assert name == "list_objects_v2"
            return FakePaginator()

        def delete_objects(self, Bucket, Delete):
            calls["deleted"].append(len(Delete["Objects"]))

    st = R2Storage("https://example.invalid", "k", "s", "bucket")
    monkeypatch.setattr(st, "_client", lambda: FakeClient())
    assert st.delete_prefix("videos/7/") == 1001
    assert calls["deleted"] == [1000, 1]
    with pytest.raises(ValueError):
        st.delete_prefix("videos/7")
