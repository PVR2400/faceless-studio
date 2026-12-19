"""Channels router."""
from __future__ import annotations

import asyncio
import base64
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..models import Channel
from ..schemas import ChannelCreate, ChannelOut
from ..services.claude_client import analyze_style_image, generate_cta_texts
from ..services.clone_ref import analyze_youtube_url
from ..services.sarvam_tts import synthesize
from ..services.music_gen import generate_track
from ..services.overlay import normalize_playlist_raw
from ..services.stock import fetch_music_bytes, fetch_music_bytes_by_url
from ..services.youtube_ref import fetch_transcript as fetch_youtube_transcript
from ..storage import get_storage

AUDIO_EXT = {".mp3", ".wav", ".ogg", ".m4a", ".flac"}

router = APIRouter(prefix="/channels", tags=["channels"])

ALLOWED_TTS_MODELS = {"bulbul:v3", "bulbul:v4-flash"}
SAMPLE_TEXTS = {
    "te-IN": "\u0c28\u0c2e\u0c38\u0c4d\u0c15\u0c3e\u0c30\u0c02. \u0c07\u0c26\u0c3f \u0c2e\u0c40 \u0c1b\u0c3e\u0c28\u0c46\u0c32\u0c4d \u0c35\u0c3e\u0c2f\u0c3f\u0c38\u0c4f\u0c4a\u0c15\u0c4d\u0c15 \u0c1a\u0c3f\u0c28\u0c4d\u0c28 \u0c2a\u0c30\u0c40\u0c15\u0c4d\u0c37. \u0c2e\u0c40\u0c15\u0c41 \u0c08 \u0c38\u0c4d\u0c35\u0c30\u0c02 \u0c28\u0c1a\u0c4d\u0c1a\u0c3f\u0c02\u0c26\u0c3e?",
    "en-IN": "Hello. This is a short preview of your channel voice. How does it sound?",
    "en-US": "Hello. This is a short preview of your channel voice. How does it sound?",
}


def _validate_voice_fields(payload: dict) -> None:
    model = payload.get("tts_model")
    if model not in (None, "") and model not in ALLOWED_TTS_MODELS:
        raise HTTPException(status_code=400, detail=f"tts_model must be one of {sorted(ALLOWED_TTS_MODELS)}")
    pace = payload.get("tts_pace")
    if pace is not None and not (0.5 <= float(pace) <= 2.0):
        raise HTTPException(status_code=400, detail="tts_pace must be between 0.5 and 2.0")
    wm_type = payload.get("watermark_type")
    if wm_type not in (None, "", "static", "motion"):
        raise HTTPException(status_code=400, detail="watermark_type must be 'static' or 'motion'")
    strip_pct = payload.get("strip_watermark_pct")
    if strip_pct is not None and not (0.0 <= float(strip_pct) <= 0.3):
        raise HTTPException(status_code=400, detail="strip_watermark_pct must be between 0 and 0.3")
    ov_type = payload.get("overlay_type")
    if ov_type not in (None, "", "static", "scroll"):
        raise HTTPException(status_code=400, detail="overlay_type must be 'static' or 'scroll'")
    ov_pos = payload.get("overlay_position")
    if ov_pos not in (None, "", "bottom-right", "bottom-left", "top-right", "top-left"):
        raise HTTPException(status_code=400, detail="overlay_position is invalid")
    if payload.get("overlay_playlist"):
        try:
            normalize_playlist_raw(payload["overlay_playlist"])
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)[:300])


@router.post("", response_model=ChannelOut, status_code=201)
async def create_channel(payload: ChannelCreate, db: AsyncSession = Depends(get_db)):
    _validate_voice_fields({"tts_model": payload.tts_model, "tts_pace": payload.tts_pace, "watermark_type": payload.watermark_type, "strip_watermark_pct": payload.strip_watermark_pct, "overlay_playlist": payload.overlay_playlist, "overlay_type": payload.overlay_type, "overlay_position": payload.overlay_position})
    ch = Channel(
        name=payload.name,
        language=payload.language,
        tts_provider=payload.tts_provider,
        voice_id=payload.voice_id,
        tts_model=payload.tts_model,
        tts_pace=payload.tts_pace,
        music_url=payload.music_url,
        watermark_text=payload.watermark_text,
        watermark_type=payload.watermark_type,
        strip_watermark_pct=payload.strip_watermark_pct,
        overlay_type=payload.overlay_type,
        overlay_text=payload.overlay_text,
        overlay_image_url=payload.overlay_image_url,
        overlay_position=payload.overlay_position,
        overlay_playlist=normalize_playlist_raw(payload.overlay_playlist),
        intro_text=payload.intro_text,
        subscribe_mid_text=payload.subscribe_mid_text,
        subscribe_end_text=payload.subscribe_end_text,
        style_transcript=payload.style_transcript,
        style_image_desc=payload.style_image_desc,
        style_prompt=payload.style_prompt,
    )
    db.add(ch)
    await db.commit()
    await db.refresh(ch)
    return ch


@router.get("", response_model=list[ChannelOut])
async def list_channels(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Channel).order_by(Channel.created_at))
    return list(result.scalars().all())


@router.patch("/{channel_id}", response_model=ChannelOut)
async def patch_channel(channel_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    _validate_voice_fields(payload)
    if "overlay_playlist" in payload:
        try:
            payload["overlay_playlist"] = normalize_playlist_raw(payload["overlay_playlist"])
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)[:300])
    for field in ("name", "language", "tts_provider", "voice_id", "tts_model", "tts_pace", "watermark_text", "watermark_type", "strip_watermark_pct", "overlay_type", "overlay_text", "overlay_image_url", "overlay_position", "overlay_playlist", "intro_text", "subscribe_mid_text", "subscribe_end_text", "style_prompt", "visual_style_prompt", "visual_segment_seconds"):
        if field in payload:
            setattr(ch, field, payload[field])
    await db.commit()
    await db.refresh(ch)
    return ch


@router.post("/{channel_id}/music", response_model=ChannelOut)
async def upload_channel_music(
    channel_id: int, file: UploadFile = File(...), db: AsyncSession = Depends(get_db)
):
    """Upload/replace the channel's default background music (looped in renders)."""
    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in AUDIO_EXT:
        raise HTTPException(status_code=400, detail=f"Unsupported audio type: {ext or '(none)'}")
    storage = get_storage()
    key = f"channels/{ch.id}/music{ext}"
    ch.music_url = storage.put_bytes(key, await file.read(), file.content_type)
    await db.commit()
    await db.refresh(ch)
    return ch


@router.delete("/{channel_id}/music", response_model=ChannelOut)
async def delete_channel_music(channel_id: int, db: AsyncSession = Depends(get_db)):
    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    ch.music_url = None
    await db.commit()
    await db.refresh(ch)
    return ch


@router.post("/{channel_id}/overlay-image", response_model=ChannelOut)
async def upload_channel_overlay_image(
    channel_id: int, file: UploadFile = File(...), db: AsyncSession = Depends(get_db)
):
    """Upload the channel's default static overlay (ad/promo) image."""
    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise HTTPException(status_code=400, detail=f"Unsupported image type: {ext or '(none)'}")
    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image too large (max 10 MB)")
    key = f"channels/{ch.id}/overlay-{uuid.uuid4().hex[:8]}{ext}"
    ch.overlay_image_url = get_storage().put_bytes(key, data, file.content_type or "image/png")
    await db.commit()
    await db.refresh(ch)
    return ch


@router.delete("/{channel_id}/overlay-image", response_model=ChannelOut)
async def delete_channel_overlay_image(channel_id: int, db: AsyncSession = Depends(get_db)):
    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    ch.overlay_image_url = None
    await db.commit()
    await db.refresh(ch)
    return ch


@router.post("/{channel_id}/fetch-music", response_model=ChannelOut)
async def fetch_channel_music(channel_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Find a royalty-free track by mood keywords and set it as channel music."""
    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    query = str(payload.get("query") or "documentary background music instrumental").strip()
    try:
        if payload.get("url"):
            got = await fetch_music_bytes_by_url(str(payload["url"]))
        else:
            got = await fetch_music_bytes(query)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)[:300])
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e)[:300])
    if got is None:
        raise HTTPException(status_code=404, detail=f"No royalty-free tracks found for '{query}' — try different keywords")
    data, ext = got
    key = f"channels/{ch.id}/music{ext}"
    ch.music_url = get_storage().put_bytes(key, data, "audio/mpeg")
    await db.commit()
    await db.refresh(ch)
    return ch


@router.post("/{channel_id}/generate-music", response_model=ChannelOut)
async def generate_channel_music(channel_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Generate an original loopable underscore locally and set it as channel music."""
    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    mood = str(payload.get("query") or payload.get("mood") or "calm documentary")
    try:
        seconds = int(payload.get("seconds") or 60)
    except (TypeError, ValueError):
        seconds = 60
    data = await asyncio.to_thread(generate_track, mood, seconds)
    key = f"channels/{ch.id}/music.wav"
    ch.music_url = get_storage().put_bytes(key, data, "audio/wav")
    await db.commit()
    await db.refresh(ch)
    return ch


@router.post("/{channel_id}/style-image", response_model=ChannelOut)
async def upload_style_image(
    channel_id: int, file: UploadFile = File(...), db: AsyncSession = Depends(get_db)
):
    """Upload a reference image; Claude Vision extracts its style description."""
    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise HTTPException(status_code=400, detail=f"Unsupported image type: {ext or '(none)'}")
    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image too large (max 10 MB)")
    mime = file.content_type or {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}[ext]
    key = f"channels/{ch.id}/style_ref{ext}"
    ch.style_image_url = get_storage().put_bytes(key, data, mime)
    try:
        ch.style_image_desc = await analyze_style_image(data, mime)
    except Exception:
        ch.style_image_desc = None  # upload still succeeds; style text optional
    await db.commit()
    await db.refresh(ch)
    return ch


@router.delete("/{channel_id}/style-image", response_model=ChannelOut)
async def delete_style_image(channel_id: int, db: AsyncSession = Depends(get_db)):
    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    ch.style_image_url = None
    ch.style_image_desc = None
    await db.commit()
    await db.refresh(ch)
    return ch


@router.post("/{channel_id}/generate-cta")
async def generate_channel_cta(channel_id: int, db: AsyncSession = Depends(get_db)):
    """AI-draft intro/subscribe notes for this channel (NOT saved — the UI
    fills the editor fields so the user can review/edit, then Save)."""
    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    try:
        result = await generate_cta_texts(ch.name, ch.language, ch.style_prompt or "")
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e)[:300])
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Could not generate intro/subscribe notes ({str(e)[:200]})",
        )
    return result.model_dump()


@router.post("/{channel_id}/style-transcript", response_model=ChannelOut)
async def set_style_transcript(channel_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    text = str(payload.get("transcript") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="transcript is empty")
    ch.style_transcript = text[:30000]
    await db.commit()
    await db.refresh(ch)
    return ch


@router.post("/{channel_id}/style-transcript-url", response_model=ChannelOut)
async def set_style_transcript_from_url(channel_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    try:
        text = await fetch_youtube_transcript(str(payload.get("url") or ""))
    except (ValueError, RuntimeError) as e:
        raise HTTPException(status_code=400, detail=str(e)[:400])
    ch.style_transcript = text[:30000]
    await db.commit()
    await db.refresh(ch)
    return ch


@router.delete("/{channel_id}/style-transcript", response_model=ChannelOut)
async def delete_style_transcript(channel_id: int, db: AsyncSession = Depends(get_db)):
    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    ch.style_transcript = None
    await db.commit()
    await db.refresh(ch)
    return ch


@router.post("/clone-analyze")
async def clone_analyze(payload: dict):
    """Analyze a YouTube reference video: metadata + transcript + thumbnail style.

    Returns everything the clone-creation form needs to prefill a new channel.
    """
    url = str(payload.get("url") or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="url is required")
    try:
        return await analyze_youtube_url(url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)[:300])
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Could not analyze that video ({str(e)[:200]}). "
            "YouTube may be blocking this server — use Create Channel and paste the transcript manually.",
        )


@router.post("/voice-preview")
async def voice_preview(payload: dict):
    """Generate a short sample in the requested voice (returned as base64 WAV)."""
    from ..services import elevenlabs_tts as el

    model = payload.get("tts_model") or None
    if not el.is_elevenlabs(model):
        _validate_voice_fields(payload)
    elif not el.tts_model_ok(model):
        raise HTTPException(status_code=400, detail="Unknown ElevenLabs model")
    language = str(payload.get("language") or "en-IN")
    # Optional custom text (e.g. a scene's own narration) — capped so a
    # preview stays a cheap, short sample.
    custom = str(payload.get("text") or "").strip()
    text = custom[:300] if custom else SAMPLE_TEXTS.get(language, SAMPLE_TEXTS["en-IN"])
    if el.is_elevenlabs(model):  # series episodes voiced by ElevenLabs (editor 🔊 Preview)
        try:
            vid = el.clean_voice_id(payload.get("voice_id"), model)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        if not vid:
            raise HTTPException(status_code=400, detail="Pick an ElevenLabs voice")
        try:
            wav = await el.synthesize(text, vid, language, model)
        except Exception as e:
            raise HTTPException(status_code=502, detail=str(e)[:400])
        return {"audio_base64": base64.b64encode(wav).decode(), "content_type": "audio/wav"}
    try:
        wav = await synthesize(
            text,
            language=language,
            voice_id=payload.get("voice_id") or None,
            model=payload.get("tts_model") or None,
            pace=float(payload.get("tts_pace") or 1.0),
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e)[:400])
    return {"audio_base64": base64.b64encode(wav).decode(), "content_type": "audio/wav"}


# ---------------------------------------------------------------- host clips
# The creator's recorded clips (intro / engagement / subscribe outro), placed
# into facts videos. See services/host_clips.py.


def _clip_fields(slot, lang) -> tuple[str, str]:
    from ..services.host_clips import LANGS, SLOTS

    if slot not in SLOTS:
        raise HTTPException(status_code=400, detail=f"slot must be one of {list(SLOTS)}")
    if lang not in LANGS:
        raise HTTPException(status_code=400, detail=f"lang must be one of {list(LANGS)}")
    return slot, lang


def _check_clip(path: Path) -> float:
    """Probe a recorded clip: must be a video with sound, max 90 s. Returns its length."""
    from ..services.host_clips import MAX_CLIP_SECONDS, probe_clip

    try:
        info = probe_clip(path)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not info["has_audio"]:
        raise HTTPException(status_code=400, detail="This clip has no sound — record it with your voice")
    if info["duration"] > MAX_CLIP_SECONDS:
        raise HTTPException(status_code=400, detail=f"Keep clips under {int(MAX_CLIP_SECONDS)} seconds "
                                                    f"(this one is {info['duration']:.0f} s)")
    return info["duration"]


@router.get("/{channel_id}/clips")
async def list_host_clips(channel_id: int, db: AsyncSession = Depends(get_db)):
    from ..services.host_clips import load_clips

    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    return {"clips": load_clips(ch.host_clips)}


@router.post("/{channel_id}/clips")
async def host_clip_upload(
    channel_id: int,
    slot: str = Form(...),
    lang: str = Form(...),
    text: str = Form(""),
    label: str = Form(""),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """Upload one recorded clip (MP4/MOV with sound, max 90 s) to the channel."""
    from ..services.host_clips import VIDEO_EXT

    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    slot, lang = _clip_fields(slot, lang)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in VIDEO_EXT:
        raise HTTPException(status_code=400, detail=f"Unsupported video type: {ext or '(none)'} — use MP4 or MOV")
    import shutil
    import tempfile

    from ..services.host_clips import dump_clips, load_clips

    key = f"channels/{ch.id}/clips/{uuid.uuid4().hex[:12]}{ext}"
    storage = get_storage()
    with tempfile.TemporaryDirectory() as td:
        local = Path(td) / f"clip{ext}"
        with open(local, "wb") as fh:
            await asyncio.to_thread(shutil.copyfileobj, file.file, fh)
        dur = await asyncio.to_thread(_check_clip, local)
        with open(local, "rb") as fh:
            url = await asyncio.to_thread(storage.put_file, key, fh, file.content_type or "video/mp4")
    clips = load_clips(ch.host_clips)
    clips.append({
        "id": uuid.uuid4().hex[:10], "slot": slot, "lang": lang, "key": key, "url": url,
        "duration": round(dur, 3), "text": (text or "").strip()[:600], "label": (label or "").strip()[:80],
    })
    ch.host_clips = dump_clips(clips)
    await db.commit()
    return {"clips": clips}


@router.patch("/{channel_id}/clips/{clip_id}")
async def host_clip_update(channel_id: int, clip_id: str, payload: dict, db: AsyncSession = Depends(get_db)):
    """Change a clip's slot, language, label or 'what I say' text."""
    from ..services.host_clips import dump_clips, load_clips

    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    clips = load_clips(ch.host_clips)
    clip = next((c for c in clips if c["id"] == clip_id), None)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    slot, lang = _clip_fields(payload.get("slot", clip["slot"]), payload.get("lang", clip["lang"]))
    clip.update(slot=slot, lang=lang)
    if "text" in payload:
        clip["text"] = str(payload["text"] or "").strip()[:600]
    if "label" in payload:
        clip["label"] = str(payload["label"] or "").strip()[:80]
    ch.host_clips = dump_clips(clips)
    await db.commit()
    return {"clips": clips}


@router.delete("/{channel_id}/clips/{clip_id}")
async def host_clip_delete(channel_id: int, clip_id: str, db: AsyncSession = Depends(get_db)):
    """Remove a clip from the library. The file is kept: videos already made
    with it still render."""
    from ..services.host_clips import dump_clips, load_clips

    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    clips = load_clips(ch.host_clips)
    left = [c for c in clips if c["id"] != clip_id]
    if len(left) == len(clips):
        raise HTTPException(status_code=404, detail="Clip not found")
    ch.host_clips = dump_clips(left)
    await db.commit()
    return {"clips": left}


# ---------------------------------------------------------------- host faces
# The creator's photos for facts-video thumbnails. See services/facts_thumb.py.


@router.get("/{channel_id}/faces")
async def list_host_faces(channel_id: int, db: AsyncSession = Depends(get_db)):
    from ..services.facts_thumb import load_faces

    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    return {"faces": load_faces(ch.host_faces)}


@router.post("/{channel_id}/faces")
async def host_face_upload(
    channel_id: int,
    mood: str = Form("shocked"),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """Upload a thumbnail photo. A PNG with a transparent background (cut-out)
    looks best; a normal photo is shown in a ring."""
    from ..services.facts_thumb import FACE_EXT, MAX_FACE_BYTES, MOODS, dump_faces, load_faces, prepare_face

    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    if mood not in MOODS:
        raise HTTPException(status_code=400, detail=f"mood must be one of {list(MOODS)}")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in FACE_EXT:
        raise HTTPException(status_code=400, detail=f"Unsupported photo type: {ext or '(none)'} — use PNG or JPG")
    data = await file.read()
    if len(data) > MAX_FACE_BYTES:
        raise HTTPException(status_code=400, detail="Photo is too big (max 15 MB)")
    try:
        png, cutout = await asyncio.to_thread(prepare_face, data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    key = f"channels/{ch.id}/faces/{uuid.uuid4().hex[:12]}.png"
    url = get_storage().put_bytes(key, png, "image/png")
    faces = load_faces(ch.host_faces)
    faces.append({"id": uuid.uuid4().hex[:10], "mood": mood, "key": key, "url": url, "cutout": cutout, "label": ""})
    ch.host_faces = dump_faces(faces)
    await db.commit()
    return {"faces": faces}


@router.delete("/{channel_id}/faces/{face_id}")
async def host_face_delete(channel_id: int, face_id: str, db: AsyncSession = Depends(get_db)):
    from ..services.facts_thumb import dump_faces, load_faces

    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    faces = load_faces(ch.host_faces)
    left = [f for f in faces if f["id"] != face_id]
    if len(left) == len(faces):
        raise HTTPException(status_code=404, detail="Photo not found")
    ch.host_faces = dump_faces(left)
    await db.commit()
    return {"faces": left}


# ---------------------------------------------------------------- facts library / ideas / saved settings


@router.get("/{channel_id}/facts-library")
async def facts_library(channel_id: int, db: AsyncSession = Depends(get_db)):
    """Facts videos already made on this channel, and per series: videos,
    facts covered and the next Part number (both languages)."""
    from ..services.facts_library import channel_facts, summarize

    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    entries = await channel_facts(db, channel_id)
    return {"videos": sorted(entries, key=lambda e: -e["id"]), "series": summarize(entries)}


@router.post("/{channel_id}/facts-ideas")
async def facts_ideas(channel_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Fresh topic ideas from Claude that this channel hasn't made yet."""
    from ..services.claude_client import suggest_fact_topics
    from ..services.facts_library import channel_facts

    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    language = str(payload.get("language") or "te-IN")
    done = list(dict.fromkeys(e["topic"] for e in await channel_facts(db, channel_id)))
    try:
        ideas = await suggest_fact_topics(language, done)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Could not get ideas: {str(e)[:200]}")
    return {"ideas": [i.model_dump() for i in ideas]}


@router.get("/{channel_id}/video-defaults")
async def get_video_defaults(channel_id: int, db: AsyncSession = Depends(get_db)):
    import json

    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    try:
        data = json.loads(ch.video_defaults or "{}")
    except Exception:
        data = {}
    return {"defaults": data if isinstance(data, dict) else {}}


@router.put("/{channel_id}/video-defaults")
async def put_video_defaults(channel_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    """Save the New Video settings (mode, facts and lesson options) for this channel."""
    import json

    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    data = payload.get("defaults")
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="defaults must be an object")
    raw = json.dumps(data, ensure_ascii=False)
    if len(raw) > 8000:
        raise HTTPException(status_code=400, detail="Settings are too large")
    ch.video_defaults = raw
    await db.commit()
    return {"defaults": data}
