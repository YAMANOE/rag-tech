from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.auth import service


class DummyMappingsResult:
    def __init__(self, row):
        self._row = row

    def mappings(self):
        return self

    def first(self):
        return self._row


def _row(**overrides):
    defaults = {
        "user_id": "user-1",
        "email": "user@example.com",
        "full_name": "User One",
        "roles": ["viewer"],
        "permissions": ["assistant.query"],
        "password_hash": service.hash_password("Secret123!"),
        "is_active": True,
        "is_deleted": False,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def test_hash_password_and_verify_password() -> None:
    hashed = service.hash_password("Secret123!")
    assert hashed.startswith("scrypt$")
    assert service.verify_password("Secret123!", hashed) is True


@pytest.mark.parametrize("stored_hash", ["", "bcrypt$abc", "scrypt$missing", "scrypt$salt$"])
def test_verify_password_rejects_malformed_hashes(stored_hash: str) -> None:
    assert service.verify_password("Secret123!", stored_hash) is False


def test_normalize_roles_orders_and_filters_roles() -> None:
    assert service._normalize_roles(["admin", "viewer", "other"]) == ["viewer", "admin"]


def test_normalize_roles_defaults_to_viewer() -> None:
    assert service._normalize_roles([]) == ["viewer"]


def test_normalize_permissions_grants_super_admin_bundle() -> None:
    permissions = service._normalize_permissions(["assistant.query"], ["super_admin"])
    assert "user.write" in permissions
    assert "audit.read" in permissions


def test_row_to_current_user_maps_expected_fields() -> None:
    user = service._row_to_current_user(
        _row(roles=["admin"], permissions=["assistant.query", "user.read"], full_name="Admin User")
    )
    assert user.fullName == "Admin User"
    assert user.roles == ["admin"]
    assert "user.read" in user.permissions


@pytest.mark.asyncio
async def test_get_current_user_returns_none_for_inactive_user(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_fetch_user(session, *, user_id=None, email=None):
        return _row(is_active=False)

    monkeypatch.setattr(service, "_fetch_user", fake_fetch_user)
    assert await service.get_current_user(AsyncMock(), "user-1") is None


@pytest.mark.asyncio
async def test_authenticate_user_returns_user_on_valid_password(monkeypatch: pytest.MonkeyPatch) -> None:
    password_hash = service.hash_password("Secret123!")

    async def fake_fetch_user(session, *, user_id=None, email=None):
        return _row(password_hash=password_hash, permissions=["assistant.query", "conflict.read"])

    monkeypatch.setattr(service, "_fetch_user", fake_fetch_user)
    user = await service.authenticate_user(AsyncMock(), "user@example.com", "Secret123!")
    assert user is not None
    assert user.email == "user@example.com"
    assert "conflict.read" in user.permissions


@pytest.mark.asyncio
async def test_authenticate_user_returns_none_on_invalid_password(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_fetch_user(session, *, user_id=None, email=None):
        return _row()

    monkeypatch.setattr(service, "_fetch_user", fake_fetch_user)
    assert await service.authenticate_user(AsyncMock(), "user@example.com", "bad-password") is None


@pytest.mark.asyncio
async def test_update_last_login_executes_update_statement() -> None:
    session = AsyncMock()
    await service.update_last_login(session, "user-1")
    assert session.execute.await_count == 1
    params = session.execute.await_args.args[1]
    assert params == {"user_id": "user-1"}


@pytest.mark.asyncio
async def test_issue_session_tokens_persists_refresh_token(monkeypatch: pytest.MonkeyPatch) -> None:
    session = AsyncMock()
    monkeypatch.setattr(service, "create_access_token", lambda user_id, email: ("access-123", 900))
    monkeypatch.setattr(service, "generate_refresh_token", lambda: "refresh-123")
    monkeypatch.setattr(service, "refresh_expiry", lambda: "future-ts")

    user = service.CurrentUser(
        userId="user-1",
        email="user@example.com",
        fullName="User One",
        roles=["viewer"],
        permissions=["assistant.query"],
        preferredLang="ar",
    )
    access_token, refresh_token, expires_in = await service.issue_session_tokens(session, user)
    assert (access_token, refresh_token, expires_in) == ("access-123", "refresh-123", 900)
    params = session.execute.await_args.args[1]
    assert params["user_id"] == "user-1"
    assert params["token_hash"] == service.hash_refresh_token("refresh-123")


@pytest.mark.asyncio
async def test_rotate_refresh_token_rejects_unknown_token() -> None:
    session = AsyncMock()
    session.execute.return_value = DummyMappingsResult(None)
    with pytest.raises(HTTPException) as exc_info:
        await service.rotate_refresh_token(session, "missing-token")
    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_rotate_refresh_token_rotates_successfully(monkeypatch: pytest.MonkeyPatch) -> None:
    session = AsyncMock()
    session.execute.side_effect = [DummyMappingsResult({"token_id": "tok-1", "user_id": "user-1"}), None]

    user = service.CurrentUser(
        userId="user-1",
        email="user@example.com",
        fullName="User One",
        roles=["viewer"],
        permissions=["assistant.query"],
        preferredLang="ar",
    )

    async def fake_get_current_user(db_session, user_id: str):
        assert user_id == "user-1"
        return user

    async def fake_issue_tokens(db_session, current_user):
        assert current_user.userId == "user-1"
        return ("access-1", "refresh-2", 900)

    monkeypatch.setattr(service, "get_current_user", fake_get_current_user)
    monkeypatch.setattr(service, "issue_session_tokens", fake_issue_tokens)

    rotated_user, access_token, refresh_token, expires_in = await service.rotate_refresh_token(session, "raw-token")
    assert rotated_user.userId == "user-1"
    assert access_token == "access-1"
    assert refresh_token == "refresh-2"
    assert expires_in == 900
    assert session.execute.await_count == 2


@pytest.mark.asyncio
async def test_revoke_refresh_token_skips_when_missing() -> None:
    session = AsyncMock()
    await service.revoke_refresh_token(session, None)
    session.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_revoke_refresh_token_updates_matching_token() -> None:
    session = AsyncMock()
    await service.revoke_refresh_token(session, "raw-token")
    params = session.execute.await_args.args[1]
    assert params["token_hash"] == service.hash_refresh_token("raw-token")

