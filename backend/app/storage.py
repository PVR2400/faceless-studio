"""Storage abstraction for Faceless Studio.

Provides LocalStorage for development and R2Storage for production
(Cloudflare R2, S3-compatible).
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import BinaryIO

from .config import settings


class StorageError(Exception):
    pass


class LocalStorage:
    """Stores files on local filesystem under LOCAL_STORAGE_DIR."""

    def __init__(self, base_dir: str):
        self.base = Path(base_dir)
        self.base.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        return self.base / key.lstrip("/")

    def presign_get(self, key: str, expires: int = 3600) -> str:
        raise StorageError("Outside AI services can't reach local files — use R2 storage (STORAGE_BACKEND=r2)")

    def get_url(self, key: str) -> str:
        return f"/files/{key}"

    def put_file(self, key: str, source: BinaryIO | bytes, content_type: str | None = None) -> str:
        dest = self._path(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(source, bytes):
            dest.write_bytes(source)
        else:
            dest.write_bytes(source.read())
        return self.get_url(key)

    def put_bytes(self, key: str, data: bytes, content_type: str | None = None) -> str:
        return self.put_file(key, data, content_type)

    def delete(self, key: str) -> None:
        p = self._path(key)
        if p.exists():
            p.unlink()

    def exists(self, key: str) -> bool:
        return self._path(key).exists()

    def delete_prefix(self, prefix: str) -> int:
        """Delete every file under prefix (a folder like "videos/12/"). Returns count."""
        import shutil

        prefix = prefix.lstrip("/")
        if not prefix.endswith("/") or prefix == "/":
            raise ValueError("prefix must be a folder ending in '/'")
        root = self._path(prefix).resolve()
        if self.base.resolve() not in root.parents:
            raise ValueError("prefix escapes the storage directory")
        if not root.is_dir():
            return 0
        count = sum(1 for p in root.rglob("*") if p.is_file())
        shutil.rmtree(root)
        return count

    def list_subfolders(self, prefix: str) -> list[str]:
        """Immediate sub-folder names under prefix, e.g. "videos/" -> ["1", "12"]."""
        root = self._path(prefix)
        if not root.is_dir():
            return []
        return sorted(p.name for p in root.iterdir() if p.is_dir())

    def get_path(self, key: str) -> Path:
        return self._path(key)

    def read_bytes(self, key: str) -> bytes:
        return self._path(key).read_bytes()


class R2Storage:
    """Stores files in Cloudflare R2 (S3-compatible)."""

    def __init__(self, endpoint: str, access_key: str, secret_key: str, bucket: str):
        self.endpoint = endpoint.rstrip("/")
        self.bucket = bucket
        self.access_key = access_key
        self.secret_key = secret_key

    def get_url(self, key: str) -> str:
        return f"/files/{key}"

    def _client(self):
        try:
            import boto3
        except ImportError:
            raise StorageError("boto3 is required for R2 storage. pip install boto3")
        return boto3.client(
            "s3",
            endpoint_url=self.endpoint,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            region_name="auto",
        )

    def put_file(self, key: str, source: BinaryIO | bytes, content_type: str | None = None) -> str:
        client = self._client()
        if isinstance(source, bytes):
            body = source
            size = len(source)
        else:
            body = source
            try:
                body.seek(0, 2)
                size = body.tell()
                body.seek(0)
            except Exception:
                size = -1
        extra = {}
        if content_type:
            extra["ContentType"] = content_type
        client.put_object(Bucket=self.bucket, Key=key, Body=body, **extra)
        return self.get_url(key)

    def put_bytes(self, key: str, data: bytes, content_type: str | None = None) -> str:
        return self.put_file(key, data, content_type)

    def delete(self, key: str) -> None:
        client = self._client()
        client.delete_object(Bucket=self.bucket, Key=key)

    def delete_prefix(self, prefix: str) -> int:
        """Delete every object under prefix (a folder like "videos/12/"). Returns count."""
        prefix = prefix.lstrip("/")
        if not prefix.endswith("/") or prefix == "/":
            raise ValueError("prefix must be a folder ending in '/'")
        client = self._client()
        deleted = 0
        paginator = client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
            # list pages hold at most 1000 keys = delete_objects' batch limit
            if keys:
                client.delete_objects(Bucket=self.bucket, Delete={"Objects": keys, "Quiet": True})
                deleted += len(keys)
        return deleted

    def list_subfolders(self, prefix: str) -> list[str]:
        """Immediate sub-folder names under prefix, e.g. "videos/" -> ["1", "12"]."""
        prefix = prefix.lstrip("/")
        client = self._client()
        names: list[str] = []
        paginator = client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix, Delimiter="/"):
            for cp in page.get("CommonPrefixes", []):
                names.append(cp["Prefix"][len(prefix):].rstrip("/"))
        return sorted(names)

    def exists(self, key: str) -> bool:
        client = self._client()
        try:
            client.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:
            return False

    def read_bytes(self, key: str) -> bytes:
        client = self._client()
        return client.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def presign_get(self, key: str, expires: int = 3600) -> str:
        """Short-lived HTTPS link to a private object (for outside AI services to fetch)."""
        client = self._client()
        return client.generate_presigned_url("get_object", Params={"Bucket": self.bucket, "Key": key.lstrip("/")},
                                             ExpiresIn=expires)

    def presign_put(self, key: str, content_type: str, expires: int = 900) -> str:
        """Pre-signed PUT URL for direct browser -> R2 uploads."""
        client = self._client()
        return client.generate_presigned_url(
            "put_object",
            Params={"Bucket": self.bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=expires,
        )

    def get_path(self, key: str) -> Path:
        """Download to temp path (for workers that need local files)."""
        import tempfile

        client = self._client()
        tmp = Path(tempfile.mkdtemp()) / Path(key).name
        client.download_file(self.bucket, key, str(tmp))
        return tmp


def public_files_ready() -> bool:
    """True when a separate public bucket is configured for viewer-facing files."""
    return bool(
        settings.STORAGE_BACKEND.lower() == "r2"
        and settings.R2_PUBLIC_BUCKET_NAME
        and settings.PUBLIC_FILES_BASE_URL
        and settings.R2_ENDPOINT_URL and settings.R2_ACCESS_KEY_ID and settings.R2_SECRET_ACCESS_KEY
    )


def put_public_bytes(key: str, data: bytes, content_type: str) -> str:
    """Upload to the PUBLIC bucket; returns the absolute public URL."""
    if not public_files_ready():
        raise StorageError("Public file hosting is not set up (R2_PUBLIC_BUCKET_NAME + PUBLIC_FILES_BASE_URL)")
    store = R2Storage(
        endpoint=settings.R2_ENDPOINT_URL,
        access_key=settings.R2_ACCESS_KEY_ID,
        secret_key=settings.R2_SECRET_ACCESS_KEY,
        bucket=settings.R2_PUBLIC_BUCKET_NAME,
    )
    store.put_bytes(key, data, content_type)
    return f"{settings.PUBLIC_FILES_BASE_URL.rstrip('/')}/{key}"


def get_storage() -> LocalStorage | R2Storage:
    backend = settings.STORAGE_BACKEND.lower()
    if backend == "r2":
        if not (settings.R2_ENDPOINT_URL and settings.R2_ACCESS_KEY_ID and settings.R2_SECRET_ACCESS_KEY):
            raise StorageError("R2 storage selected but R2 env vars are missing")
        return R2Storage(
            endpoint=settings.R2_ENDPOINT_URL,
            access_key=settings.R2_ACCESS_KEY_ID,
            secret_key=settings.R2_SECRET_ACCESS_KEY,
            bucket=settings.R2_BUCKET_NAME,
        )
    return LocalStorage(settings.LOCAL_STORAGE_DIR)