"""Configuration for Faceless Studio via environment variables."""
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = Field(
        default="postgresql+psycopg://studio:studio@localhost:5432/studio"
    )
    REDIS_URL: str = Field(default="redis://localhost:6379/0")
    STORAGE_BACKEND: str = Field(default="local")  # local | r2
    LOCAL_STORAGE_DIR: str = Field(default="/data")
    R2_ENDPOINT_URL: str = Field(default="")
    R2_ACCESS_KEY_ID: str = Field(default="")
    R2_SECRET_ACCESS_KEY: str = Field(default="")
    R2_BUCKET_NAME: str = Field(default="faceless-studio")
    # Separate PUBLIC bucket for files viewers may open (lesson notes PDFs in
    # YouTube descriptions). Never the main bucket: its keys are guessable.
    # Shared secret the web app's /backend proxy sends as X-Api-Key. When set,
    # every API route except /health and the YouTube OAuth callback needs it.
    API_SECRET: str = Field(default="")
    R2_PUBLIC_BUCKET_NAME: str = Field(default="")
    PUBLIC_FILES_BASE_URL: str = Field(default="")  # e.g. https://pub-xxxx.r2.dev
    ANTHROPIC_API_KEY: str = Field(default="")
    ANTHROPIC_BASE_URL: str = Field(default="")  # e.g. https://openrouter.ai/api/v1
    CLAUDE_MODEL: str = Field(default="claude-sonnet-5-5")
    SARVAM_API_KEY: str = Field(default="")
    SARVAM_MODEL: str = Field(default="bulbul:v3")
    SARVAM_SAMPLE_RATE: int = Field(default=48000)
    SARVAM_ENABLE_PREPROCESSING: bool = Field(default=True)
    PEXELS_API_KEY: str = Field(default="")
    STOCK_PROVIDER: str = Field(default="pixabay")  # pixabay | pexels | openverse
    PIXABAY_API_KEY: str = Field(default="")
    FAL_API_KEY: str = Field(default="")
    FAL_IMAGE_MODEL: str = Field(default="fal-ai/flux/dev")  # higher quality than schnell (~$0.025/img vs ~$0.003)
    FAL_VIDEO_MODEL: str = Field(default="fal-ai/minimax/video-01")
    IMAGE_PROVIDER: str = Field(default="fal")  # fal | gemini | pollinations | openai | auto (fal>openai>gemini>pollinations fallback chain)
    OPENAI_API_KEY: str = Field(default="")
    OPENAI_IMAGE_MODEL: str = Field(default="gpt-image-2.6-flare")  # mini successor (gpt-image-1-mini retired Dec 2026); retired names auto-map in openai_images
    OPENAI_IMAGE_QUALITY: str = Field(default="medium")  # low | medium | high | auto
    OPENAI_IMAGE_SIZE: str = Field(default="1536x1024")
    GEMINI_API_KEY: str = Field(default="")
    YOUTUBE_TRANSCRIPT_API_KEY: str = Field(default="")  # transcriptapi.com (free 100 req)
    GEMINI_IMAGE_MODEL: str = Field(default="gemini-2.5-flash-image")
    ELEVENLABS_API_KEY: str = Field(default="")
    ELEVENLABS_MODEL: str = Field(default="eleven_v3")  # Telugu + audio tags ([laughs], [whispers]); $0.08 / 1k chars
    # Web series "real talking video" (Replicate): character-in-scene shots + lip-synced clips.
    REPLICATE_API_TOKEN: str = Field(default="")
    REPLICATE_SHOT_MODEL: str = Field(default="black-forest-labs/flux-kontext-pro")
    REPLICATE_AVATAR_MODEL: str = Field(default="prunaai/p-video-avatar")  # ~$0.025 per second at 720p
    NEXT_PUBLIC_API_URL: str = Field(default="http://localhost:8000")
    # Publishing (YouTube OAuth). SECRET_KEY encrypts stored platform tokens
    # (or set TOKEN_ENCRYPTION_KEY to a ready Fernet key).
    SECRET_KEY: str = Field(default="")
    TOKEN_ENCRYPTION_KEY: str = Field(default="")
    GOOGLE_CLIENT_ID: str = Field(default="")
    GOOGLE_CLIENT_SECRET: str = Field(default="")
    GOOGLE_REDIRECT_URI: str = Field(
        default="https://grateful-reflection-production-f4228a47.up.railway.app/publish/youtube/callback"
    )
    WEB_BASE_URL: str = Field(default="https://faceless-studio-production-b9ccba81.up.railway.app")

    # Repo-root .env (shared with docker-compose, where `elevenlabs onboard` writes the key),
    # then a .env in the working directory. Real environment variables (Railway) win over both.
    # extra=ignore: the root file also holds compose-only keys that aren't settings.
    model_config = {
        "env_file": (str(Path(__file__).resolve().parents[2] / ".env"), ".env"),
        "extra": "ignore",
    }


settings = Settings()