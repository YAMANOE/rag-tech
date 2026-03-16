from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import Response

from app.auth.schemas import AccessTokenPayload
from app.core.config import settings


def _b64url_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(f"{value}{padding}".encode("ascii"))


def _sign(message: str) -> str:
    digest = hmac.new(
        settings.jwt_secret.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    return _b64url_encode(digest)


def create_access_token(subject: str, email: str) -> tuple[str, int]:
    now = int(datetime.now(UTC).timestamp())
    payload = {
        "sub": subject,
        "email": email,
        "token_type": "access",
        "iat": now,
        "exp": now + settings.access_token_ttl_seconds,
        "jti": str(uuid4()),
    }
    encoded = _b64url_encode(json.dumps(payload, separators=(",", ":"), ensure_ascii=True).encode("utf-8"))
    signature = _sign(encoded)
    return f"{encoded}.{signature}", settings.access_token_ttl_seconds


def decode_access_token(token: str) -> AccessTokenPayload | None:
    encoded, separator, signature = token.partition(".")
    if not encoded or separator != "." or not signature:
        return None
    if not hmac.compare_digest(_sign(encoded), signature):
        return None

    try:
        payload = json.loads(_b64url_decode(encoded))
    except Exception:
        return None

    if payload.get("token_type") != "access":
        return None

    now = int(datetime.now(UTC).timestamp())
    exp = int(payload.get("exp", 0))
    if exp <= now:
        return None

    return AccessTokenPayload(
        subject=str(payload.get("sub", "")),
        email=str(payload.get("email", "")),
        token_type="access",
        issued_at=int(payload.get("iat", 0)),
        expires_at=exp,
        token_id=str(payload.get("jti", "")),
    )


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def refresh_expiry() -> datetime:
    return datetime.now(UTC) + timedelta(seconds=settings.refresh_token_ttl_seconds)


def set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.auth_refresh_cookie_name,
        value=token,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="strict",
        max_age=settings.refresh_token_ttl_seconds,
        path="/",
    )


def clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.auth_refresh_cookie_name,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="strict",
        path="/",
    )
