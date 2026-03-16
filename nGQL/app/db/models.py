from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "authz"}

    user_id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = {"schema": "authz"}

    role_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    role_code: Mapped[str] = mapped_column(String(50), nullable=False)


class Permission(Base):
    __tablename__ = "permissions"
    __table_args__ = {"schema": "authz"}

    permission_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    permission_code: Mapped[str] = mapped_column(String(100), nullable=False)


class UserRole(Base):
    __tablename__ = "user_roles"
    __table_args__ = {"schema": "authz"}

    user_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("authz.users.user_id"), primary_key=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("authz.roles.role_id"), primary_key=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RolePermission(Base):
    __tablename__ = "role_permissions"
    __table_args__ = {"schema": "authz"}

    role_id: Mapped[int] = mapped_column(ForeignKey("authz.roles.role_id"), primary_key=True)
    permission_id: Mapped[int] = mapped_column(ForeignKey("authz.permissions.permission_id"), primary_key=True)


class ChatSession(Base):
    __tablename__ = "chat_sessions"
    __table_args__ = {"schema": "authz"}

    chat_session_id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True)
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("authz.users.user_id"), nullable=False)
    session_title: Mapped[str | None] = mapped_column(Text, nullable=True)
    session_status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    session_metadata: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = {"schema": "authz"}

    message_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    chat_session_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("authz.chat_sessions.chat_session_id"), nullable=False)
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("authz.users.user_id"), nullable=False)
    message_role: Mapped[str] = mapped_column(String(20), nullable=False)
    message_text: Mapped[str] = mapped_column(Text, nullable=False)
    retrieval_context: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    response_metadata: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), primary_key=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = {"schema": "authz"}

    audit_log_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    actor_user_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), ForeignKey("authz.users.user_id"), nullable=True)
    action_code: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_id: Mapped[str] = mapped_column(Text, nullable=False)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False, default="success")
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    event_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = {"schema": "authz"}

    token_id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True)
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("authz.users.user_id"), nullable=False)
    token_hash: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ConflictRecord(Base):
    __tablename__ = "conflicts"
    __table_args__ = {"schema": "analysis"}

    conflict_id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True)
    conflict_key: Mapped[str] = mapped_column(Text, nullable=False)
    conflict_type: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    source_doc_id: Mapped[str] = mapped_column(Text, nullable=False)
    source_doc_slug: Mapped[str] = mapped_column(Text, nullable=False)
    source_title_ar: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_doc_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_doc_slug: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_title_ar: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_version_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_version_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_section_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_section_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[list | dict] = mapped_column(JSONB, nullable=False, default=list)
    detector_version: Mapped[str] = mapped_column(Text, nullable=False)
    detected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ConflictRun(Base):
    __tablename__ = "conflict_runs"
    __table_args__ = {"schema": "analysis"}

    run_id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True)
    detector_version: Mapped[str] = mapped_column(Text, nullable=False)
    scope: Mapped[str] = mapped_column(Text, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    documents_scanned: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    conflicts_found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notes: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
