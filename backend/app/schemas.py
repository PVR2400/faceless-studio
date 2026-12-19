"""Pydantic schemas for API."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class ChannelCreate(BaseModel):
    name: str
    language: str  # te-IN | en-IN | en-US
    tts_provider: str  # sarvam | elevenlabs
    voice_id: Optional[str] = None
    tts_model: Optional[str] = None
    tts_pace: Optional[float] = None
    music_url: Optional[str] = None
    watermark_text: Optional[str] = None
    watermark_type: Optional[str] = None
    strip_watermark_pct: Optional[float] = None
    overlay_type: Optional[str] = None
    overlay_text: Optional[str] = None
    overlay_image_url: Optional[str] = None
    overlay_position: Optional[str] = None
    overlay_playlist: Optional[str] = None
    intro_text: Optional[str] = None
    subscribe_mid_text: Optional[str] = None
    subscribe_end_text: Optional[str] = None
    style_transcript: Optional[str] = None
    style_image_url: Optional[str] = None
    style_image_desc: Optional[str] = None
    visual_style_prompt: Optional[str] = None
    visual_segment_seconds: Optional[float] = None
    style_prompt: str = ""


class ChannelOut(ChannelCreate):
    id: int
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class VideoCreate(BaseModel):
    channel_id: int
    topic: str
    target_words: int = 1500
    kind: Optional[str] = None  # "lesson" = board-slide educational video
    class_name: Optional[str] = None  # lesson only, e.g. "10వ తరగతి"
    subject: Optional[str] = None  # lesson only, e.g. "గణితం"
    theme: Optional[str] = None  # lesson only: whiteboard (handwriting) | board (chalkboard)
    teacher: Optional[str] = None  # lesson only: female | male | none (animated teacher)
    language: Optional[str] = None  # lesson only: en-IN (default) | te-IN
    target_minutes: Optional[float] = None  # lesson only: video length; sets target_words by language + pace
    voice_pace: Optional[float] = None  # lesson only: teacher voice speed (0.8–1.15 typical)
    syllabus: Optional[str] = None  # lesson only: cbse | ap_ts (default: cbse for English, ap_ts for Telugu)
    voice_model: Optional[str] = None  # lesson only: teacher voice (Sarvam model) for every scene
    voice_id: Optional[str] = None  # lesson only: teacher voice speaker id; empty = channel default
    lesson_format: Optional[str] = None  # lesson only: "chapter" (default) | "facts" (countdown facts video)
    facts_count: Optional[int] = None  # facts only: number of facts (5–15, default 7)
    fact_seconds: Optional[int] = None  # facts only: seconds per fact (45–240, default 105)
    recent: Optional[bool] = None  # facts only: recent real events, researched with web search
    quiz: Optional[bool] = None  # facts only: 2-3 "guess first" quiz moments (default on)


class ManualVideoCreate(BaseModel):
    """User-supplied script (no Claude API): parsed into scenes locally."""

    channel_id: int
    title: str
    topic: Optional[str] = None
    description: Optional[str] = None
    tags: Optional[list[str]] = None
    script: str
    words_per_scene: int = 40


class VideoOut(BaseModel):
    id: int
    channel_id: int
    topic: str
    status: str
    target_words: int
    script: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    tags: Optional[list[str]] = None
    thumbnail_url: Optional[str] = None
    final_url: Optional[str] = None
    short_url: Optional[str] = None
    subtitles_url: Optional[str] = None
    music_url: Optional[str] = None
    music_volume: Optional[float] = None
    music_enabled: Optional[bool] = None
    overlay_type: Optional[str] = None
    overlay_text: Optional[str] = None
    overlay_image_url: Optional[str] = None
    overlay_position: Optional[str] = None
    overlay_playlist: Optional[str] = None
    clean_master_ready: Optional[bool] = None
    social_shots: Optional[str] = None
    kind: Optional[str] = None
    series_id: Optional[int] = None
    episode_no: Optional[int] = None
    youtube_url: Optional[str] = None  # latest done YouTube publication URL, if any
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class SceneOut(BaseModel):
    id: int
    video_id: int
    order: int
    narration: str
    visual_prompt: Optional[str] = None
    image_keywords: Optional[str] = None
    motion: Optional[str] = None
    audio_url: Optional[str] = None
    audio_duration: Optional[float] = None
    visual_url: Optional[str] = None
    visual_type: Optional[str] = None
    visual_kind: Optional[str] = None
    sub_visuals: Optional[str] = None
    visual_beats: Optional[str] = None
    slide: Optional[str] = None
    voice_id: Optional[str] = None
    tts_model: Optional[str] = None
    tts_pace: Optional[float] = None

    class Config:
        from_attributes = True


class ConnectionOut(BaseModel):
    id: int
    channel_id: int
    platform: str
    external_id: Optional[str] = None
    display_name: Optional[str] = None
    has_refresh_token: bool = False
    token_expires_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class PublicationOut(BaseModel):
    id: int
    video_id: int
    connection_id: int
    platform: str
    asset_kind: str = "video"
    external_id: Optional[str] = None
    url: Optional[str] = None
    privacy: Optional[str] = None
    status: str = "queued"
    error: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class JobOut(BaseModel):
    id: int
    video_id: int
    type: str
    status: str
    attempts: int
    progress: Optional[int] = None
    error: Optional[str] = None
    log: Optional[str] = None
    created_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None

    class Config:
        from_attributes = True