"""Free music library search (Openverse CC0)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..services.stock import search_music

router = APIRouter(prefix="/music", tags=["music"])


@router.get("/search")
async def search_tracks(q: str = ""):
    query = (q or "documentary background music instrumental").strip()
    try:
        tracks = await search_music(query)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e)[:300])
    return {"query": query, "tracks": tracks}
