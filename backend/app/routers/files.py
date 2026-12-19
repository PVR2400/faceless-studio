"""Serve stored files (LocalStorage in dev, R2 proxy in prod) with HTTP Range.

Video playback needs byte-range streaming: without it the browser must
download the whole MP4 (hundreds of MB) before playing, which looks like a
hung black player and stalls the whole page. R2 objects are streamed chunk
by chunk via get_object(Range=...) — never buffered fully in memory.
"""
from __future__ import annotations

import mimetypes
import re

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response, StreamingResponse

from ..storage import LocalStorage, R2Storage, get_storage

router = APIRouter(tags=["files"])

_RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)$")


def _parse_range(header: str | None, total: int) -> tuple[int, int]:
    """Parse a single Range header into inclusive (start, end). Raises ValueError."""
    if not header:
        return 0, total - 1
    m = _RANGE_RE.match(header.strip())
    if not m:
        raise ValueError("bad range")
    start_s, end_s = m.group(1), m.group(2)
    if start_s == "" and end_s == "":
        raise ValueError("bad range")
    if start_s == "":  # suffix: last N bytes
        n = int(end_s)
        if n <= 0:
            raise ValueError("bad range")
        return max(0, total - n), total - 1
    start = int(start_s)
    end = int(end_s) if end_s else total - 1
    if start >= total:
        raise ValueError("range beyond EOF")
    return start, min(end, total - 1)


def _download_name(request: Request, key: str) -> str:
    """Safe ASCII file name for Content-Disposition (keeps the key's extension)."""
    ext = ("." + key.rsplit(".", 1)[-1]) if "." in key.rsplit("/", 1)[-1] else ""
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", request.query_params.get("name") or "").strip("-.")[:80]
    if not base:
        base = re.sub(r"[^A-Za-z0-9._-]+", "-", key.rsplit("/", 1)[-1]).strip("-.") or "download"
    return base if base.lower().endswith(ext.lower()) else base + ext


@router.get("/files/{path:path}")
async def serve_file(path: str, request: Request):
    storage = get_storage()
    key = path.lstrip("/")
    content_type = mimetypes.guess_type(key)[0] or "application/octet-stream"
    headers_base = {"Cache-Control": "no-cache", "Accept-Ranges": "bytes"}
    if request.query_params.get("download"):
        # ?download=1[&name=...] -> save as a file instead of playing in the tab
        headers_base["Content-Disposition"] = f'attachment; filename="{_download_name(request, key)}"'

    if isinstance(storage, LocalStorage):
        base = storage.base.resolve()
        target = storage.get_path(key).resolve()
        if not str(target).startswith(str(base)) or not target.is_file():
            raise HTTPException(status_code=404, detail="File not found")
        # Starlette FileResponse handles Range requests itself.
        return FileResponse(target, media_type=content_type, headers=headers_base)

    client = storage._client()
    try:
        head = client.head_object(Bucket=storage.bucket, Key=key)
    except Exception:
        raise HTTPException(status_code=404, detail="File not found")
    total = int(head.get("ContentLength") or 0)
    ctype = head.get("ContentType") or content_type

    range_header = request.headers.get("range")
    try:
        start, end = _parse_range(range_header, total)
    except ValueError:
        return Response(
            status_code=416,
            headers={**headers_base, "Content-Range": f"bytes */{total}"},
        )

    if range_header:
        body = client.get_object(Bucket=storage.bucket, Key=key, Range=f"bytes={start}-{end}")["Body"]
        status = 206
        headers = {
            **headers_base,
            "Content-Range": f"bytes {start}-{end}/{total}",
            "Content-Length": str(end - start + 1),
        }
    else:
        body = client.get_object(Bucket=storage.bucket, Key=key)["Body"]
        status = 200
        headers = {**headers_base, "Content-Length": str(total)}

    def _iter():
        try:
            while True:
                chunk = body.read(256 * 1024)
                if not chunk:
                    break
                yield chunk
        finally:
            try:
                body.close()
            except Exception:
                pass

    return StreamingResponse(_iter(), status_code=status, media_type=ctype, headers=headers)
