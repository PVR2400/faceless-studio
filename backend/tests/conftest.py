"""Shared test configuration.

Windows: async psycopg needs the Selector event loop (local dev only).
DB integration tests are opt-in via FS_RUN_DB_TESTS=1 (with DATABASE_URL /
REDIS_URL pointing at a migrated test database) so unit tests run anywhere.
"""
import asyncio
import os
import sys

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://studio:studio@localhost:5432/studio"
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("LOCAL_STORAGE_DIR", "./testdata")
