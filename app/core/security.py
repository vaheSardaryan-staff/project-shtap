"""Password hashing (scrypt) and access tokens (JWT, HS256)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

import jwt

from app.core.config import Settings
from app.domain.staff import User

_N, _R, _P, _DKLEN = 2 ** 14, 8, 1, 32
_ALGORITHM = "HS256"
_ISSUER = "shtap"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=_DKLEN)
    return f"scrypt${_N}${_R}${_P}${_b64(salt)}${_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, expected = stored.split("$")
        if scheme != "scrypt":
            return False
        dk = hashlib.scrypt(password.encode(), salt=_unb64(salt), n=int(n), r=int(r), p=int(p),
                            dklen=len(_unb64(expected)))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(dk, _unb64(expected))


# Hashed for unknown users too, so timing does not reveal valid usernames.
DUMMY_HASH = hash_password("not-a-real-password")


def create_access_token(user: User, settings: Settings) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": user.username, "role": user.role.value, "staff_id": user.staff_id,
        "name": user.display_name, "iss": _ISSUER, "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_ttl_minutes),
    }
    return jwt.encode(claims, settings.resolved_jwt_secret(), algorithm=_ALGORITHM)


def decode_access_token(token: str, settings: Settings) -> Dict[str, Any]:
    """Raises ``jwt.InvalidTokenError`` on a bad signature, expiry or issuer."""
    return jwt.decode(token, settings.resolved_jwt_secret(), algorithms=[_ALGORITHM],
                      issuer=_ISSUER, options={"require": ["exp", "sub", "role"]})
