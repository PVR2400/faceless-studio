"""Database models for Faceless Studio."""
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class Channel(Base):
    __tablename__ = "channels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    language: Mapped[str] = mapped_column(String(20), nullable=False)  # te-IN | en-IN | en-US
    tts_provider: Mapped[str] = mapped_column(String(20), nullable=False)  # sarvam | elevenlabs
    voice_id: Mapped[str] = mapped_column(String(255), nullable=True)
    tts_model: Mapped[str | None] = mapped_column(String(30), nullable=True)
    tts_pace: Mapped[float | None] = mapped_column(nullable=True)
    music_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    watermark_text: Mapped[str | None] = mapped_column(String(255), nullable=True)
    watermark_type: Mapped[str | None] = mapped_column(String(20), nullable=True)  # static | motion
    strip_watermark_pct: Mapped[float | None] = mapped_column(nullable=True)  # bottom crop fraction at render
    overlay_type: Mapped[str | None] = mapped_column(String(20), nullable=True)  # static | scroll
    overlay_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    overlay_image_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    overlay_position: Mapped[str | None] = mapped_column(String(20), nullable=True)
    overlay_playlist: Mapped[str | None] = mapped_column(Text, nullable=True)
    intro_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    subscribe_mid_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    subscribe_end_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    style_transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    style_image_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    style_image_desc: Mapped[str | None] = mapped_column(Text, nullable=True)
    visual_style_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)  # consistency lock appended to every AI image prompt
    visual_segment_seconds: Mapped[float | None] = mapped_column(nullable=True)  # new visual every ~N seconds within a scene (default 5)
    style_prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    host_clips: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list of the creator's recorded clips (services/host_clips.py)
    host_faces: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list of the creator's thumbnail photos (services/facts_thumb.py)
    video_defaults: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON: saved New Video settings (facts / lesson)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")

    videos: Mapped[list["Video"]] = relationship("Video", back_populates="channel")


class Video(Base):
    __tablename__ = "videos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    channel_id: Mapped[int] = mapped_column(Integer, ForeignKey("channels.id"), nullable=False)
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(30),
        default="draft",
    )  # draft, scripting, scripted, voicing, voiced, visuals_ready, rendering, rendered, failed
    target_words: Mapped[int] = mapped_column(Integer, default=1500)
    script: Mapped[str] = mapped_column(Text, nullable=True)
    title: Mapped[str] = mapped_column(String(500), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    tags: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=True)
    thumbnail_url: Mapped[str] = mapped_column(String(1024), nullable=True)
    final_url: Mapped[str] = mapped_column(String(1024), nullable=True)
    short_url: Mapped[str] = mapped_column(String(1024), nullable=True)
    subtitles_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)  # script-aligned SRT from the last render
    music_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    music_volume: Mapped[float | None] = mapped_column(nullable=True)
    music_enabled: Mapped[bool | None] = mapped_column(nullable=True)
    overlay_type: Mapped[str | None] = mapped_column(String(20), nullable=True)  # static | scroll
    overlay_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    overlay_image_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    overlay_position: Mapped[str | None] = mapped_column(String(20), nullable=True)
    overlay_playlist: Mapped[str | None] = mapped_column(Text, nullable=True)
    clean_master_ready: Mapped[bool | None] = mapped_column(nullable=True)
    social_shots: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON manifest of vertical Part-01..N shorts
    kind: Mapped[str | None] = mapped_column(String(20), nullable=True)  # null/story = documentary | lesson = board-slide lesson
    lesson: Mapped[str | None] = mapped_column(Text, nullable=True)  # lesson JSON (slides/items) for kind=lesson
    series_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("series.id"), nullable=True)  # web series episode / movie
    episode_no: Mapped[int | None] = mapped_column(Integer, nullable=True)  # episode number (movies: null)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")

    channel: Mapped["Channel"] = relationship("Channel", back_populates="videos")
    scenes: Mapped[list["Scene"]] = relationship("Scene", back_populates="video", order_by="Scene.order")
    jobs: Mapped[list["Job"]] = relationship("Job", back_populates="video")


class Series(Base):
    """A web series: story bible (characters, voices, portraits, places, week
    plans) in `bible` JSON; episodes are Videos (kind=lesson, format=story)."""
    __tablename__ = "series"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    channel_id: Mapped[int] = mapped_column(Integer, ForeignKey("channels.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False, default="New series")
    language: Mapped[str] = mapped_column(String(10), nullable=False, default="te-IN")
    genres: Mapped[str] = mapped_column(String(300), nullable=False, default="")  # comma-separated
    idea: Mapped[str | None] = mapped_column(Text, nullable=True)
    episode_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=18)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="planning")  # planning|ready|failed
    bible: Mapped[str | None] = mapped_column(Text, nullable=True)
    job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # the setup / portrait job
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")


class Scene(Base):
    __tablename__ = "scenes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    video_id: Mapped[int] = mapped_column(Integer, ForeignKey("videos.id"), nullable=False)
    order: Mapped[int] = mapped_column(Integer, nullable=False)
    narration: Mapped[str] = mapped_column(Text, nullable=False, default="")
    visual_prompt: Mapped[str] = mapped_column(Text, nullable=True)
    image_keywords: Mapped[str | None] = mapped_column(String(255), nullable=True)
    motion: Mapped[str] = mapped_column(String(20), nullable=True)  # zoom_in|zoom_out|pan_left|pan_right|null
    audio_url: Mapped[str] = mapped_column(String(1024), nullable=True)
    audio_duration: Mapped[float] = mapped_column(nullable=True)
    visual_url: Mapped[str] = mapped_column(String(1024), nullable=True)
    visual_type: Mapped[str] = mapped_column(String(20), nullable=True)  # image | video
    visual_kind: Mapped[str | None] = mapped_column(String(20), nullable=True)  # preferred generation kind: image | video
    sub_visuals: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list of extra visuals so a long scene cuts every few seconds
    visual_beats: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list of user-reviewed/edited split prompts for generation
    slide: Mapped[str | None] = mapped_column(Text, nullable=True)  # lesson board state {"slide": i, "reveal": k}
    # Per-scene voice override (multi-speaker); nulls inherit the channel voice.
    voice_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    tts_model: Mapped[str | None] = mapped_column(String(30), nullable=True)
    tts_pace: Mapped[float | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")

    video: Mapped["Video"] = relationship("Video", back_populates="scenes")


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    video_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("videos.id"), nullable=True)  # null for standalone jobs (shots)
    type: Mapped[str] = mapped_column(String(20), nullable=False)  # script|voice|render
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued|running|done|failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    progress: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 0-100 (render jobs report scene progress)
    error: Mapped[str] = mapped_column(Text, nullable=True)
    log: Mapped[str] = mapped_column(Text, nullable=True, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)

    video: Mapped["Video"] = relationship("Video", back_populates="jobs")


class PlatformConnection(Base):
    """OAuth connection from one of our channels to a platform (youtube/fb/ig).

    Tokens are stored Fernet-encrypted (access + refresh). One row per
    (channel, platform); reconnecting updates the same row.
    """

    __tablename__ = "platform_connections"
    __table_args__ = (UniqueConstraint("channel_id", "platform", name="uq_conn_channel_platform"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(20), nullable=False)  # youtube | facebook | instagram
    external_id: Mapped[str] = mapped_column(String(255), nullable=True)  # YT channel id / page id / ig user id
    display_name: Mapped[str] = mapped_column(String(255), nullable=True)
    access_token_enc: Mapped[str] = mapped_column(Text, nullable=True)
    refresh_token_enc: Mapped[str] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scopes: Mapped[str] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()", onupdate=lambda: datetime.now(timezone.utc))

    channel: Mapped["Channel"] = relationship("Channel", backref="platform_connections")


class Publication(Base):
    """One published asset (full video now; shorts/reels can reuse asset_kind)."""

    __tablename__ = "publications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id"), nullable=False, index=True)
    connection_id: Mapped[int] = mapped_column(ForeignKey("platform_connections.id"), nullable=False)
    platform: Mapped[str] = mapped_column(String(20), nullable=False)
    asset_kind: Mapped[str] = mapped_column(String(20), nullable=False, default="video")  # video | short | reel
    job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    external_id: Mapped[str] = mapped_column(String(255), nullable=True)
    url: Mapped[str] = mapped_column(String(1024), nullable=True)
    privacy: Mapped[str] = mapped_column(String(20), nullable=True)
    publish_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # scheduled go-public time (YouTube flips it)
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued|uploading|done|failed
    error: Mapped[str] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()", onupdate=lambda: datetime.now(timezone.utc))

    video: Mapped["Video"] = relationship("Video", backref="publications")
    connection: Mapped["PlatformConnection"] = relationship("PlatformConnection", backref="publications")