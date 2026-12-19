"""Facts thumbnails with the creator's face."""
import io

import pytest
from PIL import Image, ImageDraw

from app.services.facts_thumb import (build_facts_thumbnail, facts_thumb_text, facts_thumbnail_for, load_faces,
                                      pick_face, prepare_face, shock_picture_url)


def _png(img):
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def _cutout():
    img = Image.new("RGBA", (600, 900), (0, 0, 0, 0))
    ImageDraw.Draw(img).ellipse([150, 100, 450, 500], fill=(230, 190, 160, 255))
    return _png(img)


def test_prepare_face_detects_cutout_and_trims():
    png, cut = prepare_face(_cutout())
    assert cut is True
    assert Image.open(io.BytesIO(png)).size == (301, 401)
    photo = io.BytesIO()
    Image.new("RGB", (800, 1000), (100, 120, 140)).save(photo, "JPEG")
    png2, cut2 = prepare_face(photo.getvalue())
    assert cut2 is False and Image.open(io.BytesIO(png2)).size == (800, 1000)
    with pytest.raises(ValueError):
        prepare_face(b"not an image")


def test_pick_face_prefers_shocked_cutouts():
    faces = load_faces([
        {"id": "a", "mood": "smiling", "url": "/files/a.png", "cutout": True},
        {"id": "b", "mood": "shocked", "url": "/files/b.png", "cutout": False},
        {"id": "c", "mood": "shocked", "url": "/files/c.png", "cutout": True},
        {"id": "x", "mood": "shocked"},  # no url -> dropped
    ])
    assert [f["id"] for f in faces] == ["a", "b", "c"]
    assert all(pick_face(faces, s)["id"] == "c" for s in range(5))
    assert pick_face([], 1) is None


LESSON = {"format": "facts", "facts_count": 3, "title": "Space facts that will blow your mind",
          "slides": [
              {"type": "title", "title": "T", "items": []},
              {"type": "points", "title": "#3 · Venus", "items": [{"picture_url": "/files/p3.png"}]},
              {"type": "points", "title": "#2 · Mars", "items": [{"picture_url": "/files/p2.png"}]},
              {"type": "points", "title": "#1 · Neutron stars", "items": [{"show": "x"}]},
          ]}


def test_shock_picture_and_text_defaults():
    assert shock_picture_url(LESSON) == "/files/p2.png"  # #1 has none -> nearest before it
    t = facts_thumb_text(LESSON)
    assert t == {"title": "Space facts that will", "tag": "#1 is shocking"}
    assert facts_thumb_text({**LESSON, "thumb": {"title": "SPACE SHOCK", "tag": ""}})["tag"] == ""


@pytest.mark.parametrize("face_cut", [True, False, None])
def test_build_thumbnail_sizes(face_cut):
    face = None
    if face_cut is not None:
        face = prepare_face(_cutout())[0] if face_cut else prepare_face(_png(Image.new("RGB", (500, 600), "tan")))[0]
    pic = _png(Image.new("RGB", (900, 600), (20, 40, 90)))
    jpg = build_facts_thumbnail("Space Shock", "#1 is unbelievable", 7, face, bool(face_cut), pic, "My Channel")
    assert Image.open(io.BytesIO(jpg)).size == (1280, 720)


def test_facts_thumbnail_for_reads_face_and_picture_from_storage():
    class Store:
        def __init__(self):
            self.read = []

        def read_bytes(self, key):
            self.read.append(key)
            return _cutout() if key.startswith("faces") else _png(Image.new("RGB", (640, 360), "navy"))

    class Ch:
        name = "Facts"
        host_faces = '[{"id": "f", "mood": "shocked", "url": "/files/faces/f.png", "cutout": true}]'

    st = Store()
    jpg = facts_thumbnail_for(LESSON, "", Ch(), st, seed=1)
    assert Image.open(io.BytesIO(jpg)).size == (1280, 720)
    assert st.read == ["faces/f.png", "p2.png"]
