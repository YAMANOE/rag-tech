from __future__ import annotations

<<<<<<< HEAD
from datetime import UTC, datetime, timedelta
from typing import Any
=======
from datetime import datetime, timedelta, timezone
>>>>>>> origin/khaled
from uuid import UUID, uuid4

from sqlalchemy import and_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog, ChatMessage, ChatSession, Permission, Role, RolePermission, User, UserRole


async def has_permission(session: AsyncSession, user_id: str, *permission_codes: str) -> bool:
    permission_stmt = (
        select(Permission.permission_id)
        .select_from(User)
        .join(UserRole, UserRole.user_id == User.user_id)
        .join(Role, Role.role_id == UserRole.role_id)
        .join(RolePermission, RolePermission.role_id == Role.role_id)
        .join(Permission, Permission.permission_id == RolePermission.permission_id)
        .where(
            and_(
                User.user_id == user_id,
                User.is_active.is_(True),
                User.is_deleted.is_(False),
                UserRole.revoked_at.is_(None),
                Permission.permission_code.in_(permission_codes),
            )
        )
        .limit(1)
    )
    result = await session.execute(permission_stmt)
    return result.scalar_one_or_none() is not None


<<<<<<< HEAD
async def has_chatbot_query_permission(session: AsyncSession, user_id: str) -> bool:
    return await has_permission(session, user_id, "assistant.query", "chatbot.query")


async def ensure_chat_partition(session: AsyncSession, timestamp: datetime | None = None) -> None:
    await session.execute(
        text("SELECT authz.ensure_chat_partition_for(:target_ts)"),
        {"target_ts": timestamp or datetime.now(UTC)},
    )
=======
async def has_permission(session: AsyncSession, user_id: str, permission_code: str) -> bool:
    permission_stmt = (
        select(Permission.permission_id)
        .select_from(User)
        .join(UserRole, UserRole.user_id == User.user_id)
        .join(Role, Role.role_id == UserRole.role_id)
        .join(RolePermission, RolePermission.role_id == Role.role_id)
        .join(Permission, Permission.permission_id == RolePermission.permission_id)
        .where(
            and_(
                User.user_id == user_id,
                User.is_active.is_(True),
                User.is_deleted.is_(False),
                UserRole.revoked_at.is_(None),
                Permission.permission_code == permission_code,
            )
        )
        .limit(1)
    )
    result = await session.execute(permission_stmt)
    return result.scalar_one_or_none() is not None
>>>>>>> origin/khaled


async def get_session_messages(session: AsyncSession, session_id: str, user_id: str) -> list[dict[str, str]]:
    stmt = (
        select(ChatMessage.message_role, ChatMessage.message_text)
        .where(
            and_(
                ChatMessage.chat_session_id == session_id,
                ChatMessage.user_id == user_id,
            )
        )
        .order_by(ChatMessage.created_at.asc(), ChatMessage.message_id.asc())
    )
    result = await session.execute(stmt)

    history: list[dict[str, str]] = []
    for role, text_value in result.all():
        history.append({"role": role, "content": text_value})
    return history


async def get_session_messages_for_ui(session: AsyncSession, session_id: str, user_id: str) -> list[dict[str, Any]]:
    result = await session.execute(
        text(
            """
            SELECT message_id::text, message_role, message_text, created_at, retrieval_context, response_metadata
            FROM authz.chat_messages
            WHERE chat_session_id = :session_id
              AND user_id = :user_id
            ORDER BY created_at ASC, message_id ASC
            """
        ),
        {"session_id": session_id, "user_id": user_id},
    )
    rows = result.mappings().all()
    payload: list[dict[str, Any]] = []
    for row in rows:
        response_metadata = dict(row["response_metadata"] or {})
        retrieval_context = dict(row["retrieval_context"] or {})
        payload.append(
            {
                "id": str(row["message_id"]),
                "role": str(row["message_role"]),
                "content": str(row["message_text"]),
                "timestamp": row["created_at"].isoformat(),
                "suggestions": list(response_metadata.get("suggestions", [])),
                "references": list(retrieval_context.get("references", [])),
            }
        )
    return payload


async def list_user_sessions(session: AsyncSession, user_id: str) -> list[dict[str, str | int | None]]:
    result = await session.execute(
        text(
            """
            SELECT
              chat_session_id::text AS chat_session_id,
              session_title,
              last_message_preview,
              message_count,
              last_activity_at,
              started_at
            FROM authz.chat_sessions
            WHERE user_id = :user_id
              AND session_status = 'active'
            ORDER BY last_activity_at DESC
            """
        ),
        {"user_id": user_id},
    )
    rows = result.mappings().all()
    return [
        {
            "id": str(row["chat_session_id"]),
            "title": row["session_title"],
            "lastMessagePreview": row["last_message_preview"],
            "messageCount": int(row["message_count"]),
            "lastActivityAt": row["last_activity_at"].isoformat(),
            "startedAt": row["started_at"].isoformat(),
        }
        for row in rows
    ]


async def create_session(session: AsyncSession, user_id: str, title: str | None, channel: str = "web") -> str:
    model = ChatSession(
        chat_session_id=str(uuid4()),
        user_id=user_id,
        session_title=title,
        session_status="active",
        session_metadata={"channel": channel},
    )
    session.add(model)
    await session.flush()
    return str(model.chat_session_id)


async def ensure_chat_session(session: AsyncSession, session_id: str, user_id: str) -> None:
    existing = await session.execute(
        select(ChatSession.chat_session_id).where(
            and_(
                ChatSession.chat_session_id == session_id,
                ChatSession.user_id == user_id,
            )
        )
    )
    if existing.scalar_one_or_none() is not None:
        return

    model = ChatSession(
        chat_session_id=session_id,
        user_id=user_id,
        session_title="",
        session_status="active",
        session_metadata={"channel": "api"},
    )
    session.add(model)
    await session.flush()


async def get_session_memory(session: AsyncSession, session_id: str, user_id: str) -> dict[str, Any]:
    result = await session.execute(
        select(ChatSession.session_metadata).where(
            and_(
                ChatSession.chat_session_id == session_id,
                ChatSession.user_id == user_id,
            )
        )
    )
    memory = result.scalar_one_or_none()
    if isinstance(memory, dict):
        return memory
    return {}


async def update_session_memory(
    session: AsyncSession,
    session_id: str,
    user_id: str,
    memory: dict[str, Any],
) -> None:
    existing = await session.execute(
        select(ChatSession).where(
            and_(
                ChatSession.chat_session_id == session_id,
                ChatSession.user_id == user_id,
            )
        )
    )
    row = existing.scalar_one_or_none()
    if row is None:
        return
    row.session_metadata = memory
    await session.flush()


async def assert_session_owner(session: AsyncSession, session_id: str, user_id: str) -> bool:
    result = await session.execute(
        select(ChatSession.chat_session_id).where(
            and_(
                ChatSession.chat_session_id == session_id,
                ChatSession.user_id == user_id,
            )
        )
    )
    return result.scalar_one_or_none() is not None


async def delete_session(session: AsyncSession, session_id: str, user_id: str) -> bool:
    if not await assert_session_owner(session, session_id, user_id):
        return False

    await session.execute(
        text(
            """
            DELETE FROM authz.chat_messages
            WHERE chat_session_id = :session_id
              AND user_id = :user_id
            """
        ),
        {"session_id": session_id, "user_id": user_id},
    )
    await session.execute(
        text(
            """
            DELETE FROM authz.chat_sessions
            WHERE chat_session_id = :session_id
              AND user_id = :user_id
            """
        ),
        {"session_id": session_id, "user_id": user_id},
    )
    return True


async def get_session_title(session: AsyncSession, session_id: str) -> str | None:
    result = await session.execute(
        select(ChatSession.session_title).where(ChatSession.chat_session_id == session_id)
    )
    return result.scalar_one_or_none()


async def update_session_title(session: AsyncSession, session_id: str, title: str) -> None:
    existing = await session.execute(
        select(ChatSession).where(ChatSession.chat_session_id == session_id)
    )
    row = existing.scalar_one_or_none()
    if row is not None:
        row.session_title = title
        await session.flush()


async def append_chat_exchange(
    session: AsyncSession,
    *,
    session_id: str,
    user_id: str,
    user_message: str,
    ai_reply: str,
    sources: list[str] | None = None,
<<<<<<< HEAD
    retrieval_context: list[dict[str, Any]] | None = None,
    response_metadata: dict[str, Any] | None = None,
) -> tuple[dict[str, str], dict[str, str]]:
    await ensure_chat_partition(session)
    await ensure_chat_session(session, session_id, user_id)

    user_created_at = datetime.now(UTC)
    assistant_created_at = user_created_at + timedelta(milliseconds=1)
    user_row = ChatMessage(
        message_id=str(uuid4()),
        chat_session_id=session_id,
        user_id=user_id,
        message_role="user",
        message_text=user_message,
        retrieval_context={},
        response_metadata={},
        created_at=user_created_at,
    )
    assistant_row = ChatMessage(
        message_id=str(uuid4()),
        chat_session_id=session_id,
        user_id=user_id,
        message_role="assistant",
        message_text=ai_reply,
        retrieval_context={
            "sources": sources or [],
            "references": retrieval_context or [],
        },
        response_metadata={
            "agent": "self-rag-v2",
            "sources": sources or [],
            **(response_metadata or {}),
        },
        created_at=assistant_created_at,
    )
    session.add(user_row)
    session.add(assistant_row)
    await session.flush()

    return (
        {
            "id": str(user_row.message_id),
            "role": "user",
            "content": user_message,
            "timestamp": user_created_at.isoformat(),
        },
        {
            "id": str(assistant_row.message_id),
            "role": "assistant",
            "content": ai_reply,
            "timestamp": assistant_created_at.isoformat(),
            "suggestions": list((response_metadata or {}).get("suggestions", [])),
            "references": list(retrieval_context or []),
        },
=======
    resources: list[dict[str, str]] | None = None,
) -> None:
    await ensure_chat_session(session, session_id, user_id)

    now = datetime.now(timezone.utc)
    assistant_now = now + timedelta(microseconds=1)
    session.add(
        ChatMessage(
            message_id=str(uuid4()),
            chat_session_id=session_id,
            user_id=user_id,
            message_role="user",
            message_text=user_message,
            retrieval_context={},
            response_metadata={},
            created_at=now,
        )
    )
    session.add(
        ChatMessage(
            message_id=str(uuid4()),
            chat_session_id=session_id,
            user_id=user_id,
            message_role="assistant",
            message_text=ai_reply,
            retrieval_context={"resources": resources or []},
            response_metadata={"agent": "langgraph-gemini-flash", "sources": sources or []},
            created_at=assistant_now,
        )
>>>>>>> origin/khaled
    )


async def log_audit(
    session: AsyncSession,
    *,
    user_id: str | None,
    action_code: str,
    entity_type: str,
    entity_id: str,
    outcome: str,
    entity_label: str | None = None,
    reason: str | None = None,
    details: dict | None = None,
) -> None:
    session.add(
        AuditLog(
            actor_user_id=user_id,
            action_code=action_code,
            entity_type=entity_type,
            entity_id=entity_id,
            outcome=outcome,
            reason=reason,
            details=details or {},
        )
    )


async def list_admin_users(session: AsyncSession) -> list[dict[str, str | bool | list[str] | None]]:
    result = await session.execute(
        text(
            """
            SELECT
              u.user_id::text AS user_id,
              u.email::text AS email,
              COALESCE(u.full_name, u.email::text) AS full_name,
              COALESCE(
                ARRAY_AGG(DISTINCT r.role_code)
                FILTER (WHERE ur.revoked_at IS NULL AND r.role_code IS NOT NULL),
                ARRAY[]::text[]
              ) AS roles,
              u.is_active,
              u.created_at,
              u.last_login_at
            FROM authz.users u
            LEFT JOIN authz.user_roles ur ON ur.user_id = u.user_id
            LEFT JOIN authz.roles r ON r.role_id = ur.role_id
            WHERE u.is_deleted = FALSE
            GROUP BY u.user_id, u.email, u.full_name, u.is_active, u.created_at, u.last_login_at
            ORDER BY u.created_at DESC
            """
        )
    )
    rows = result.mappings().all()
    return [
        {
            "userId": str(row["user_id"]),
            "email": str(row["email"]),
            "fullName": str(row["full_name"]),
            "roles": list(row["roles"] or []),
            "isActive": bool(row["is_active"]),
            "createdAt": row["created_at"].isoformat() if row["created_at"] else None,
            "lastLogin": row["last_login_at"].isoformat() if row["last_login_at"] else None,
        }
        for row in rows
    ]


async def create_user_with_role(
    session: AsyncSession,
    *,
    email: str,
    password_hash: str,
    full_name: str,
    role_code: str,
    actor_user_id: str | None = None,
) -> str:
    result = await session.execute(
        text(
            """
            INSERT INTO authz.users (email, password_hash, full_name, email_verified_at, created_by, updated_by)
            VALUES (:email, :password_hash, :full_name, NOW(), :actor_user_id, :actor_user_id)
            RETURNING user_id::text
            """
        ),
        {
            "email": email,
            "password_hash": password_hash,
            "full_name": full_name,
            "actor_user_id": actor_user_id,
        },
    )
    user_id = str(result.scalar_one())
    await session.execute(
        text(
            """
            INSERT INTO authz.user_roles (user_id, role_id, assigned_by, assignment_reason)
            SELECT :user_id, role_id, :actor_user_id, :assignment_reason
            FROM authz.roles
            WHERE role_code = :role_code
            """
        ),
        {
            "user_id": user_id,
            "role_code": role_code,
            "actor_user_id": actor_user_id,
            "assignment_reason": "Account created",
        },
    )
    return user_id


async def update_user_role(
    session: AsyncSession,
    *,
    target_user_id: str,
    role_code: str,
    actor_user_id: str,
) -> bool:
    result = await session.execute(
        text("SELECT 1 FROM authz.users WHERE user_id = :user_id AND is_deleted = FALSE"),
        {"user_id": target_user_id},
    )
    if result.scalar_one_or_none() is None:
        return False

    role_result = await session.execute(
        text("SELECT role_id FROM authz.roles WHERE role_code = :role_code LIMIT 1"),
        {"role_code": role_code},
    )
    role_id = role_result.scalar_one_or_none()
    if role_id is None:
        return False

    await session.execute(
        text(
            """
            UPDATE authz.user_roles
            SET revoked_at = NOW(), revoked_by = :actor_user_id
            WHERE user_id = :target_user_id
              AND revoked_at IS NULL
              AND role_id <> :role_id
            """
        ),
        {
            "actor_user_id": actor_user_id,
            "target_user_id": target_user_id,
            "role_id": role_id,
        },
    )
    await session.execute(
        text(
            """
            INSERT INTO authz.user_roles (user_id, role_id, assigned_by, assignment_reason)
            VALUES (:target_user_id, :role_id, :actor_user_id, 'Role updated')
            ON CONFLICT (user_id, role_id) DO UPDATE
            SET revoked_at = NULL,
                revoked_by = NULL,
                assigned_at = NOW(),
                assigned_by = EXCLUDED.assigned_by,
                assignment_reason = EXCLUDED.assignment_reason
            """
        ),
        {
            "target_user_id": target_user_id,
            "role_id": role_id,
            "actor_user_id": actor_user_id,
        },
    )
    return True


async def soft_delete_user(session: AsyncSession, *, target_user_id: str, actor_user_id: str) -> bool:
    result = await session.execute(
        text(
            """
            UPDATE authz.users
            SET is_active = FALSE,
                is_deleted = TRUE,
                deleted_at = NOW(),
                deleted_by = :actor_user_id
            WHERE user_id = :target_user_id
              AND is_deleted = FALSE
            RETURNING user_id::text
            """
        ),
        {
            "actor_user_id": actor_user_id,
            "target_user_id": target_user_id,
        },
    )
    deleted_user_id = result.scalar_one_or_none()
    if deleted_user_id is None:
        return False

    await session.execute(
        text(
            """
            UPDATE authz.user_roles
            SET revoked_at = NOW(), revoked_by = :actor_user_id
            WHERE user_id = :target_user_id
              AND revoked_at IS NULL
            """
        ),
        {
            "actor_user_id": actor_user_id,
            "target_user_id": target_user_id,
        },
    )
    await session.execute(
        text(
            """
            UPDATE authz.refresh_tokens
            SET revoked_at = NOW()
            WHERE user_id = :target_user_id
              AND revoked_at IS NULL
            """
        ),
        {"target_user_id": target_user_id},
    )
    return True


async def list_audit_logs(session: AsyncSession) -> list[dict[str, str | dict | None]]:
    result = await session.execute(
        text(
            """
            SELECT
              audit_log_id::text AS audit_log_id,
              COALESCE(actor_email::text, 'system') AS actor_email,
              action_code,
              entity_type,
              entity_id,
              COALESCE(host(ip_address), '-') AS ip_address,
              outcome,
              details,
              event_timestamp
            FROM authz.audit_logs
            ORDER BY event_timestamp DESC
            LIMIT 500
            """
        )
    )
    rows = result.mappings().all()
    return [
        {
            "id": str(row["audit_log_id"]),
            "actorEmail": str(row["actor_email"]),
            "actionCode": str(row["action_code"]),
            "resourceType": str(row["entity_type"]),
            "resourceId": str(row["entity_id"]),
            "ipAddress": str(row["ip_address"]),
            "outcome": str(row["outcome"]),
            "metadata": dict(row["details"] or {}),
            "createdAt": row["event_timestamp"].isoformat(),
        }
        for row in rows
    ]


def normalize_uuid(raw_value: str) -> str:
    return str(UUID(raw_value))
