"""Password hashing (Argon2id), token helpers and password policy."""
from __future__ import annotations

import hashlib
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings

_settings = get_settings()

# Argon2id with argon2-cffi defaults (RFC 9106 "low memory" profile).
_hasher = PasswordHasher()

# A pre-computed hash used to equalise timing when the e-mail does not exist.
_DUMMY_HASH = _hasher.hash("milkcast-timing-equaliser")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


PASSWORD_MIN_LENGTH = 10


def password_policy_errors(password: str) -> list[str]:
    errors: list[str] = []
    if len(password) < PASSWORD_MIN_LENGTH:
        errors.append(f"must be at least {PASSWORD_MIN_LENGTH} characters")
    if len(password) > 128:
        errors.append("must be at most 128 characters")
    if not re.search(r"[A-Za-z]", password):
        errors.append("must contain a letter")
    if not re.search(r"\d", password):
        errors.append("must contain a digit")
    return errors


# --- Opaque tokens -----------------------------------------------------------------


def new_opaque_token() -> str:
    return secrets.token_urlsafe(48)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def new_session_id() -> str:
    return str(uuid.uuid4())


# --- JWT access tokens ----------------------------------------------------------------


def create_access_token(*, user_id: int, org_id: int, role: str, session_id: str, token_version: int) -> tuple[str, int]:
    now = datetime.now(timezone.utc)
    expires_in = _settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "org": org_id,
        "role": role,
        "sid": session_id,
        "tv": token_version,
        "iss": _settings.JWT_ISSUER,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
        "type": "access",
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, _settings.JWT_SECRET_KEY, algorithm=_settings.JWT_ALGORITHM), expires_in


class TokenError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            _settings.JWT_SECRET_KEY,
            algorithms=[_settings.JWT_ALGORITHM],
            issuer=_settings.JWT_ISSUER,
            options={"require": ["exp", "iat", "sub", "sid", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("TOKEN_EXPIRED", "Access token has expired") from exc
    except jwt.PyJWTError as exc:
        raise TokenError("INVALID_TOKEN", "Invalid access token") from exc
    if payload.get("type") != "access":
        raise TokenError("INVALID_TOKEN", "Invalid token type")
    return payload
