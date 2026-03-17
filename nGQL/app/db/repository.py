from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    AuditLog,
    ChatMessage,
    ChatSession,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
)


async def has_chatbot_query_permission(session: AsyncSession, user_id: str) -> bool:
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
                Permission.permission_code == "chatbot.query",
            )
        )
        .limit(1)
    )
    result = await session.execute(permission_stmt)
    return result.scalar_one_or_none() is not None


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


async def get_session_messages(session: AsyncSession, session_id: str, user_id: str) -> list[dict[str, str]]:
    stmt = (
        select(ChatMessage.message_role, ChatMessage.message_text)
        .where(
            and_(
                ChatMessage.chat_session_id == session_id,
                ChatMessage.user_id == user_id,
            )
        )
        .order_by(ChatMessage.created_at.asc())
    )
    result = await session.execute(stmt)

    history: list[dict[str, str]] = []
    for role, text in result.all():
        history.append({"role": role, "content": text})
    return history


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


async def get_session_title(session: AsyncSession, session_id: str) -> str | None:
    result = await session.execute(
        select(ChatSession.session_title).where(
            ChatSession.chat_session_id == session_id
        )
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
    )


async def log_audit(
    session: AsyncSession,
    *,
    user_id: str,
    session_id: str,
    outcome: str,
    reason: str | None = None,
) -> None:
    session.add(
        AuditLog(
            actor_user_id=user_id,
            action_code="EXECUTE_QUERY",
            entity_type="assistant",
            entity_id=session_id,
            outcome=outcome,
            reason=reason,
            details={"source": "nGQL-api"},
        )
    )


def normalize_uuid(raw_value: str) -> str:
    return str(UUID(raw_value))
