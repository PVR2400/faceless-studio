"""Serve stored files (LocalStorage in dev, R2 proxy in prod)."""
from __future__ import annotations

import mimetypes

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response

from ..storage import LocalStorage, get_storage

router = APIRouter(tags=["files"])


@router.get("/files/{path:path}")
async def serve_file(path: str):
    storage = get_storage()
    key = path.lstrip("/")
    content_type = mimetypes.guess_type(key)[0] or "application/octet-stream"

    if isinstance(storage, LocalStorage):
        base = storage.base.resolve()
        target = storage.get_path(key).resolve()
        if not str(target).startswith(str(base)) or not target.is_file():
            raise HTTPException(status_code=404, detail="File not found")
        return FileResponse(target, media_type=content_type)

    if not storage.exists(key):
        raise HTTPException(status_code=404, detail="File not found")
    return Response(storage.read_bytes(key), media_type=content_type)
