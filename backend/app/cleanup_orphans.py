"""One-off cleanup: remove stored files of videos that were deleted before
file cleanup existed (they left videos/{id}/ folders behind in storage).

Safe by default — a dry run that only lists what it would delete:

    python -m app.cleanup_orphans            # dry run
    python -m app.cleanup_orphans --apply    # actually delete

Needs the same env as the api (DATABASE_URL + STORAGE_BACKEND/R2_* vars).
Only folders named videos/<number>/ whose number is NOT a video in the
database are touched. Channel files and shots are never touched.
"""
from __future__ import annotations

import argparse
import asyncio
import sys

from sqlalchemy import select

from .db import AsyncSessionLocal
from .models import Video
from .storage import get_storage


async def _video_ids() -> set[int]:
    async with AsyncSessionLocal() as session:
        rows = await session.execute(select(Video.id))
        return {int(r[0]) for r in rows}


def find_orphans(folders: list[str], live_ids: set[int]) -> list[int]:
    """Numeric folder names that don't belong to a live video."""
    return sorted(int(f) for f in folders if f.isdigit() and int(f) not in live_ids)


async def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="delete (default is a dry run)")
    ap.add_argument(
        "--allow-empty-db", action="store_true",
        help="allow --apply when the database has no videos (guards against a wrong DATABASE_URL)",
    )
    args = ap.parse_args(argv)

    storage = get_storage()
    live = await _video_ids()
    folders = await asyncio.to_thread(storage.list_subfolders, "videos/")
    orphans = find_orphans(folders, live)

    print(f"Videos in database: {len(live)}")
    print(f"Video folders in storage: {len(folders)}")
    print(f"Orphaned folders (video deleted): {len(orphans)}"
          + (f" -> ids {orphans}" if orphans else ""))
    if not orphans:
        return 0
    if not args.apply:
        print("\nDry run — nothing deleted. Re-run with --apply to delete these folders.")
        return 0
    if not live and not args.allow_empty_db:
        print("\nRefusing: the database has no videos at all, so EVERY folder looks orphaned. "
              "Check DATABASE_URL points at the real database, or pass --allow-empty-db.")
        return 2

    total = 0
    for vid in orphans:
        n = await asyncio.to_thread(storage.delete_prefix, f"videos/{vid}/")
        total += n
        print(f"  videos/{vid}/  -> removed {n} file(s)")
    print(f"\nDone: removed {total} file(s) from {len(orphans)} folder(s).")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
