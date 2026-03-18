from __future__ import annotations

import base64
import json
import time

from app.core.security import _sign_raw, verify_access_token


def _b64url(data: dict[str, object]) -> str:
    raw = json.dumps(data, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("utf-8").rstrip("=")


def _token(payload: dict[str, object]) -> str:
    encoded = _b64url(payload)
    return f"{encoded}.{_sign_raw(encoded)}"


def test_verify_access_token_accepts_backend_payload_shape() -> None:
    now = int(time.time())
    token = _token(
        {
            "sub": "user-new-1",
            "email": "new@example.com",
            "token_type": "access",
            "iat": now,
            "exp": now + 300,
            "jti": "jti-new",
        }
    )

    user = verify_access_token(token)
    assert user is not None
    assert user.user_id == "user-new-1"
    assert user.email == "new@example.com"


def test_verify_access_token_accepts_legacy_payload_shape() -> None:
    now = int(time.time())
    token = _token(
        {
            "userId": "user-old-1",
            "email": "old@example.com",
            "tokenType": "access",
            "exp": now + 300,
        }
    )

    user = verify_access_token(token)
    assert user is not None
    assert user.user_id == "user-old-1"
    assert user.email == "old@example.com"
