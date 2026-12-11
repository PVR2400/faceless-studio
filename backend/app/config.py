"""Configuration for Faceless Studio via environment variables."""
from pydantic import PostgresDsn, Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: PostgresDsn = Field(
        default="postgresql+psycopg://studio:studio@localhost:5432/studio"
    )
    REDIS_URL: str = Field(default="redis://localhost:6379/0")
    STORAGE_BACKEND: str = Field(default="local")  # local | r2
    LOCAL_STORAGE_DIR: str = Field(default="/data")
    R2_ENDPOINT_URL: str = Field(default="")
    R2_ACCESS_KEY_ID: str = Field(default="")
    R2_SECRET_ACCESS_KEY: str = Field(default="")
    R2_BUCKET_NAME: str = Field(default="faceless-studio")
    ANTHROPIC_API_KEY: str = Field(default="")
    CLAUDE_MODEL: str = Field(default="claude-sonnet-5-5")
    SARVAM_API_KEY: str = Field(default="")
    ELEVENLABS_API_KEY: str = Field(default="")
    NEXT_PUBLIC_API_URL: str = Field(default="http://localhost:8000")

    model_config = {"env_file": ".env", "env_prefix": "STUDIO_"}


settings = Settings()