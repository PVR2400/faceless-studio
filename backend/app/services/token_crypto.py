"""Fernet encryption for stored platform OAuth tokens.

Key resolution: TOKEN_ENCRYPTION_KEY (a ready Fernet key) if set and valid,
else derived deterministically from SECRET_KEY (SHA-256 -> Fernet key) so a
single env var is enough to configure in Railway. Never log keys/tokens.
"""
from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from ..config import settings


def _fernet() -> Fernet:
    raw = (settings.TOKEN_ENCRYPTION_KEY or "").strip()
    if raw:
        try:
            return Fernet(raw.encode())
        except Exception:
            pass  # fall through to derived key
    seed = (settings.SECRET_KEY or "").strip() or "faceless-studio-dev-secret-change-me"
    key = base64.urlsafe_b64encode(hashlib.sha256(seed.encode()).digest())
    return Fernet(key)


def encrypt(plain: str | None) -> str | None:
    if not plain:
        return None
    return _fernet().encrypt(plain.encode()).decode()


def decrypt(enc: str | None) -> str | None:
    if not enc:
        return None
    try:
        return _fernet().decrypt(enc.encode()).decode()
    except (InvalidToken, Exception):
        return None
