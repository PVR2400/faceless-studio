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
