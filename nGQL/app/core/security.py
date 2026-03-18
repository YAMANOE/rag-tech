from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass

from app.core.config import settings


@dataclass
class AuthenticatedUser:
    user_id: str
    email: str


def _base64url_decode(value: str) -> str:
    padding = "=" * ((4 - len(value) % 4) % 4)
    raw = base64.urlsafe_b64decode((value + padding).encode("utf-8"))
    return raw.decode("utf-8")


def _sign_raw(payload: str) -> str:
    digest = hmac.new(
        settings.jwt_secret.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    return base64.urlsafe_b64encode(digest).decode("utf-8").rstrip("=")


def parse_bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    prefix = "Bearer "
    if not authorization.startswith(prefix):
        return None
    token = authorization[len(prefix) :].strip()
    return token or None


def verify_access_token(token: str | None) -> AuthenticatedUser | None:
    if not token:
        return None

    parts = token.split(".")
    if len(parts) != 2:
        return None

    encoded_payload, signature = parts
    expected = _sign_raw(encoded_payload)
    if not hmac.compare_digest(signature.encode("utf-8"), expected.encode("utf-8")):
        return None

    try:
        payload_raw = _base64url_decode(encoded_payload)
        payload = json.loads(payload_raw)
    except Exception:
        return None

    token_type = str(payload.get("token_type") or payload.get("tokenType") or "").strip().lower()
    if token_type != "access":
        return None

    try:
        exp = int(payload.get("exp", 0))
    except Exception:
        return None

    if exp <= int(time.time()):
        return None

    user_id = str(payload.get("sub") or payload.get("userId") or "").strip()
    email = str(payload.get("email", "")).strip()
    if not user_id or not email:
        return None

    return AuthenticatedUser(user_id=user_id, email=email)
