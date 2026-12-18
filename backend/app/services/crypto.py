from __future__ import annotations

import base64
import hashlib
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ..config import get_settings, load_or_create_secret

PREFIX = "enc:v1:"


def _key() -> bytes:
    return hashlib.sha256(load_or_create_secret(get_settings())).digest()


def encrypt_text(plain: str | None) -> str:
    if not plain:
        return ""
    nonce = os.urandom(12)
    ct = AESGCM(_key()).encrypt(nonce, plain.encode("utf-8"), None)
    return PREFIX + base64.urlsafe_b64encode(nonce + ct).decode("ascii")


def decrypt_text(token: str | None) -> str:
    if not token:
        return ""
    if not token.startswith(PREFIX):
        return ""
    raw = base64.urlsafe_b64decode(token[len(PREFIX):])
    nonce, ct = raw[:12], raw[12:]
    return AESGCM(_key()).decrypt(nonce, ct, None).decode("utf-8")
