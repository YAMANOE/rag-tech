from __future__ import annotations

import json
from datetime import UTC, datetime

from fastapi import Response

from app.auth.tokens import (
    _b64url_encode,
    _sign,
    clear_refresh_cookie,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_refresh_token,
    refresh_expiry,
    set_refresh_cookie,
)


def _make_token(payload: dict[str, object]) -> str:
    encoded = _b64url_encode(json.dumps(payload, separators=(",", ":"), ensure_ascii=True).encode("utf-8"))
    return f"{encoded}.{_sign(encoded)}"


def test_create_access_token_round_trip() -> None:
    token, ttl = create_access_token("user-1", "user@example.com")
    payload = decode_access_token(token)
    assert ttl > 0
    assert payload is not None
    assert payload.subject == "user-1"
    assert payload.email == "user@example.com"


def test_decode_access_token_rejects_tampered_signature() -> None:
    token, _ = create_access_token("user-1", "user@example.com")
    assert decode_access_token(f"{token}x") is None


def test_decode_access_token_rejects_wrong_token_type() -> None:
    now = int(datetime.now(UTC).timestamp())
    token = _make_token(
        {
            "sub": "user-1",
            "email": "user@example.com",
            "token_type": "refresh",
            "iat": now,
            "exp": now + 60,
            "jti": "token-1",
        }
    )
    assert decode_access_token(token) is None


def test_decode_access_token_rejects_expired_token() -> None:
    now = int(datetime.now(UTC).timestamp())
    token = _make_token(
        {
            "sub": "user-1",
            "email": "user@example.com",
            "token_type": "access",
            "iat": now - 120,
            "exp": now - 60,
            "jti": "token-1",
        }
    )
    assert decode_access_token(token) is None


def test_decode_access_token_rejects_malformed_payload() -> None:
    assert decode_access_token("not-a-token") is None


def test_generate_refresh_token_returns_random_strings() -> None:
    first = generate_refresh_token()
    second = generate_refresh_token()
    assert first != second
    assert len(first) > 20


def test_hash_refresh_token_is_deterministic() -> None:
    assert hash_refresh_token("abc") == hash_refresh_token("abc")
    assert hash_refresh_token("abc") != hash_refresh_token("xyz")


def test_refresh_expiry_is_in_future() -> None:
    assert refresh_expiry() > datetime.now(UTC)


def test_set_refresh_cookie_sets_header() -> None:
    response = Response()
    set_refresh_cookie(response, "token-123")
    header = response.headers.get("set-cookie", "")
    assert "regtech_rt=token-123" in header
    assert "HttpOnly" in header


def test_clear_refresh_cookie_sets_expired_cookie() -> None:
    response = Response()
    clear_refresh_cookie(response)
    header = response.headers.get("set-cookie", "")
    assert "regtech_rt=" in header
    assert "expires=" in header.lower() or "max-age=0" in header.lower()

