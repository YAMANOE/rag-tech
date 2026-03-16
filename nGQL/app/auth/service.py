from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.schemas import CurrentUser
from app.auth.tokens import (
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
    refresh_expiry,
)


USER_SELECT_SQL_TEMPLATE = """
    SELECT
      u.user_id::text AS user_id,
      u.email::text AS email,
      COALESCE(u.full_name, u.email::text) AS full_name,
      COALESCE(
        ARRAY_AGG(DISTINCT r.role_code)
        FILTER (WHERE ur.revoked_at IS NULL AND r.role_code IS NOT NULL),
        ARRAY[]::text[]
      ) AS roles,
      COALESCE(
        ARRAY_AGG(DISTINCT p.permission_code)
        FILTER (WHERE ur.revoked_at IS NULL AND p.permission_code IS NOT NULL),
        ARRAY[]::text[]
      ) AS permissions,
      u.password_hash AS password_hash,
      u.is_active AS is_active,
      u.is_deleted AS is_deleted
    FROM authz.users u
    LEFT JOIN authz.user_roles ur ON ur.user_id = u.user_id
    LEFT JOIN authz.roles r ON r.role_id = ur.role_id
    LEFT JOIN authz.role_permissions rp ON rp.role_id = r.role_id
    LEFT JOIN authz.permissions p ON p.permission_id = rp.permission_id
    WHERE ({email_clause}) AND u.is_deleted = FALSE
    GROUP BY u.user_id, u.email, u.full_name, u.password_hash, u.is_active, u.is_deleted
    LIMIT 1
    """
    


def _normalize_roles(raw_roles: list[str]) -> list[str]:
    roles = {role for role in raw_roles if role in {"super_admin", "admin", "viewer"}}
    if not roles:
        roles.add("viewer")
    return sorted(roles, key=lambda value: ["viewer", "admin", "super_admin"].index(value))


def _normalize_permissions(raw_permissions: list[str], roles: list[str]) -> list[str]:
    permissions = set(raw_permissions)
    if "super_admin" in roles:
        permissions.update(
            {
                "regulation.read",
                "regulation.upload",
                "assistant.query",
                "audit.read",
                "conflict.read",
                "user.read",
                "user.write",
            }
        )
    return sorted(permissions)


def _row_to_current_user(row: Any) -> CurrentUser:
    roles = _normalize_roles(list(row.roles or []))
    permissions = _normalize_permissions(list(row.permissions or []), roles)
    return CurrentUser(
        userId=str(row.user_id),
        email=str(row.email),
        fullName=str(row.full_name),
        roles=roles,  # type: ignore[arg-type]
        permissions=permissions,
        preferredLang="ar",
    )


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt.encode("utf-8"),
        n=16384,
        r=8,
        p=1,
        dklen=64,
    ).hex()
    return f"scrypt${salt}${digest}"


def verify_password(password: str, stored_hash: str | None) -> bool:
    if not stored_hash:
        return False

    scheme, separator, remainder = stored_hash.partition("$")
    if scheme != "scrypt" or separator != "$":
        return False
    salt, separator, digest = remainder.partition("$")
    if not salt or separator != "$" or not digest:
        return False

    computed = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt.encode("utf-8"),
        n=16384,
        r=8,
        p=1,
        dklen=64,
    ).hex()
    return hmac.compare_digest(computed, digest)


async def _fetch_user(session: AsyncSession, *, user_id: str | None = None, email: str | None = None) -> Any | None:
    if user_id:
        stmt = text(USER_SELECT_SQL_TEMPLATE.replace("{email_clause}", "u.user_id = :user_id"))
        result = await session.execute(stmt, {"user_id": user_id})
    elif email:
        stmt = text(USER_SELECT_SQL_TEMPLATE.replace("{email_clause}", "u.email = :email"))
        result = await session.execute(stmt, {"email": email})
    else:
        raise ValueError("Either user_id or email must be provided.")
    return result.mappings().first()


async def get_current_user(session: AsyncSession, user_id: str) -> CurrentUser | None:
    row = await _fetch_user(session, user_id=user_id)
    if row is None or not row.is_active:
        return None
    return _row_to_current_user(row)


async def authenticate_user(session: AsyncSession, email: str, password: str) -> CurrentUser | None:
    row = await _fetch_user(session, email=email)
    if row is None or not row.is_active:
        return None
    if not verify_password(password, row.password_hash):
        return None
    return _row_to_current_user(row)


async def update_last_login(session: AsyncSession, user_id: str) -> None:
    await session.execute(
        text("UPDATE authz.users SET last_login_at = NOW() WHERE user_id = :user_id"),
        {"user_id": user_id},
    )


async def issue_session_tokens(session: AsyncSession, user: CurrentUser) -> tuple[str, str, int]:
    access_token, expires_in = create_access_token(user.userId, user.email)
    refresh_token = generate_refresh_token()
    await session.execute(
        text(
            """
            INSERT INTO authz.refresh_tokens (user_id, token_hash, expires_at)
            VALUES (:user_id, :token_hash, :expires_at)
            """
        ),
        {
            "user_id": user.userId,
            "token_hash": hash_refresh_token(refresh_token),
            "expires_at": refresh_expiry(),
        },
    )
    return access_token, refresh_token, expires_in


async def rotate_refresh_token(session: AsyncSession, raw_token: str) -> tuple[CurrentUser, str, str, int]:
    hashed = hash_refresh_token(raw_token)
    result = await session.execute(
        text(
            """
            SELECT rt.token_id::text, rt.user_id::text AS user_id
            FROM authz.refresh_tokens rt
            JOIN authz.users u ON u.user_id = rt.user_id
            WHERE rt.token_hash = :token_hash
              AND rt.revoked_at IS NULL
              AND rt.expires_at > NOW()
              AND u.is_active = TRUE
              AND u.is_deleted = FALSE
            LIMIT 1
            """
        ),
        {"token_hash": hashed},
    )
    token_row = result.mappings().first()
    if token_row is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

    await session.execute(
        text(
            """
            UPDATE authz.refresh_tokens
            SET revoked_at = NOW(), rotated_at = NOW(), last_used_at = NOW()
            WHERE token_id = :token_id
            """
        ),
        {"token_id": token_row["token_id"]},
    )

    user = await get_current_user(session, str(token_row["user_id"]))
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User session no longer exists.")

    access_token, refresh_token, expires_in = await issue_session_tokens(session, user)
    return user, access_token, refresh_token, expires_in


async def revoke_refresh_token(session: AsyncSession, raw_token: str | None) -> None:
    if not raw_token:
        return
    await session.execute(
        text(
            """
            UPDATE authz.refresh_tokens
            SET revoked_at = NOW(), last_used_at = NOW()
            WHERE token_hash = :token_hash
              AND revoked_at IS NULL
            """
        ),
        {"token_hash": hash_refresh_token(raw_token)},
    )
