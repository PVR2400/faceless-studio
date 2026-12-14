"""Overlay playlist parsing/resolution (ad slots rotating on a loop).

Item shape (JSON stored in channels/videos.overlay_playlist):
  {"kind": "image"|"scroll"|"text", "text": str, "image_url": str,
   "position": "bottom-right"|..., "seconds": 30|60|90|...}

Items play sequentially for their slot duration; the whole playlist
loops until the video ends (FFmpeg enable='between(mod(t,T),start,end)').
Legacy single-overlay fields are converted to a one-item playlist
(30s slot) when no playlist is stored.
"""
from __future__ import annotations

import json

KINDS = {"image", "scroll", "text"}
POSITIONS = {"bottom-right", "bottom-left", "top-right", "top-left"}


def _norm_seconds(value) -> int:
    try:
        s = int(value or 30)
    except (TypeError, ValueError):
        s = 30
    s = max(30, min(600, s))
    return ((s + 29) // 30) * 30  # round UP to a multiple of 30


def parse_playlist(raw: str | None) -> list[dict]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    out: list[dict] = []
    for it in data:
        if not isinstance(it, dict):
            continue
        kind = str(it.get("kind") or it.get("type") or "").strip().lower()
        if kind not in KINDS:
            continue
        raw_pos = str(it.get("position") or "bottom-right").strip().lower()
        style = str(it.get("style") or "banner").strip().lower()
        if style not in ("banner", "scorebug"):
            style = "banner"
        if kind in ("scroll", "text") and style != "scorebug":
            position = "top" if raw_pos.startswith("top") else "bottom"
        elif kind == "text" and style == "scorebug":
            if raw_pos in POSITIONS:
                position = raw_pos
            elif raw_pos.startswith("top"):
                position = "top-right" if "right" in raw_pos else "top-left"
            elif raw_pos.startswith("bottom"):
                position = "bottom-right" if "left" not in raw_pos else "bottom-left"
            else:
                position = "top-left"
        else:
            position = raw_pos if raw_pos in POSITIONS else "bottom-right"
        out.append(
            {
                "kind": kind,
                "text": str(it.get("text") or ""),
                "image_url": str(it.get("image_url") or ""),
                "position": position,
                "style": style,
                "seconds": _norm_seconds(it.get("seconds")),
            }
        )
    return out


def serialize_playlist(items: list[dict]) -> str:
    return json.dumps(items)


def legacy_item(otype, text, image_url, position) -> list[dict]:
    kind = {"static": "image", "scroll": "scroll"}.get((otype or "").strip().lower())
    if not kind:
        return []
    return [
        {
            "kind": kind,
            "text": text or "",
            "image_url": image_url or "",
            "position": position if position in POSITIONS else "bottom-right",
            "seconds": 30,
        }
    ]


def effective_items(video, channel) -> list[dict]:
    """Resolve playlist for a render: video playlist > channel playlist >
    video legacy single > channel legacy single."""
    for source in (
        getattr(video, "overlay_playlist", None),
        getattr(channel, "overlay_playlist", None) if channel else None,
    ):
        items = parse_playlist(source)
        if items:
            return items
    for owner in (video, channel):
        if owner is None:
            continue
        items = legacy_item(
            getattr(owner, "overlay_type", None),
            getattr(owner, "overlay_text", None),
            getattr(owner, "overlay_image_url", None),
            getattr(owner, "overlay_position", None),
        )
        if items:
            return items
    return []


def normalize_playlist_raw(raw) -> str | None:
    """Validate + normalize a playlist JSON string for storage.

    Raises ValueError on malformed JSON / invalid kinds. Seconds are
    rounded UP to multiples of 30 (min 30, max 600). Empty -> None.
    """
    if raw is None or raw == "":
        return None
    if isinstance(raw, list):
        data = raw
    elif isinstance(raw, str):
        try:
            data = json.loads(raw)
        except Exception as e:
            raise ValueError(f"overlay_playlist is not valid JSON: {e}")
    else:
        raise ValueError("overlay_playlist must be a JSON string")
    if not isinstance(data, list):
        raise ValueError("overlay_playlist must be a JSON list")
    out: list[dict] = []
    for it in data:
        if not isinstance(it, dict):
            raise ValueError("overlay_playlist items must be objects")
        kind = str(it.get("kind") or it.get("type") or "").strip().lower()
        if kind not in KINDS:
            raise ValueError("overlay item kind must be 'image', 'scroll' or 'text'")
        raw_pos = str(it.get("position") or "bottom-right").strip().lower()
        style = str(it.get("style") or "banner").strip().lower()
        if style not in ("banner", "scorebug"):
            style = "banner"
        if kind in ("scroll", "text") and style != "scorebug":
            position = "top" if raw_pos.startswith("top") else "bottom"
        elif kind == "text" and style == "scorebug":
            if raw_pos in POSITIONS:
                position = raw_pos
            elif raw_pos.startswith("top"):
                position = "top-right" if "right" in raw_pos else "top-left"
            elif raw_pos.startswith("bottom"):
                position = "bottom-right" if "left" not in raw_pos else "bottom-left"
            else:
                position = "top-left"
        else:
            position = raw_pos if raw_pos in POSITIONS else "bottom-right"
        out.append(
            {
                "kind": kind,
                "text": str(it.get("text") or ""),
                "image_url": str(it.get("image_url") or ""),
                "position": position,
                "style": style,
                "seconds": _norm_seconds(it.get("seconds")),
            }
        )
    return json.dumps(out) if out else None
