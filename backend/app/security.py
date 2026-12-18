from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from argon2 import PasswordHasher

from .config import get_settings, load_or_create_secret

_hasher = PasswordHasher()
SESSION_COOKIE = "opsdock_session"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    if not password_hash:
        return False
    try:
        return _hasher.verify(password_hash, password)
    except Exception:
        return False


def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64d(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def create_session_token(user_id: int, session_version: int) -> str:
    s = get_settings()
    exp = int(time.time()) + s.session_ttl_days * 86400
    payload_raw = json.dumps({"uid": user_id, "sv": session_version, "exp": exp}, separators=(",", ":"))
    payload = _b64e(payload_raw.encode("utf-8"))
    sig = _b64e(hmac.new(load_or_create_secret(s), payload.encode("ascii"), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def verify_session_token(token: str) -> tuple[int, int] | None:
    try:
        payload, sig = token.split(".", 1)
        s = get_settings()
        expected = _b64e(hmac.new(load_or_create_secret(s), payload.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return None
        data = json.loads(_b64d(payload))
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        return int(data["uid"]), int(data["sv"])
    except Exception:
        return None
