from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


CANONICAL_PERMISSIONS = [
    ("regulation.read", "View legislation metadata and details.", "regulation", "read"),
    ("regulation.upload", "Upload regulation source documents and parsed content.", "regulation", "create"),
    ("assistant.query", "Use the legal assistant and persist chat sessions.", "chatbot", "query"),
    ("audit.read", "View immutable audit log records.", "audit", "read"),
    ("conflict.read", "Read graph-native conflict analysis results.", "conflict", "read"),
    ("user.read", "Read user directory and role assignments.", "user", "read"),
    ("user.write", "Create, update, and delete users and role assignments.", "user", "manage"),
]


ROLE_PERMISSIONS = {
    "super_admin": [item[0] for item in CANONICAL_PERMISSIONS],
    "admin": [
        "regulation.read",
        "regulation.upload",
        "assistant.query",
        "audit.read",
        "conflict.read",
        "user.read",
    ],
    "viewer": [
        "regulation.read",
        "assistant.query",
        "conflict.read",
    ],
}


SCHEMA_SQL = [
    """
    CREATE TABLE IF NOT EXISTS authz.refresh_tokens (
        token_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        user_id UUID NOT NULL REFERENCES authz.users(user_id) ON DELETE CASCADE,
        token_hash TEXT NOT NULL UNIQUE,
        expires_at TIMESTAMPTZ NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        last_used_at TIMESTAMPTZ,
        rotated_at TIMESTAMPTZ,
        revoked_at TIMESTAMPTZ
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user_active
        ON authz.refresh_tokens (user_id, expires_at)
        WHERE revoked_at IS NULL;
    """,
    """
    CREATE SCHEMA IF NOT EXISTS analysis;
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.conflict_runs (
        run_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        detector_version TEXT NOT NULL,
        scope TEXT NOT NULL DEFAULT 'full',
        started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        finished_at TIMESTAMPTZ,
        status TEXT NOT NULL DEFAULT 'running',
        documents_scanned INTEGER NOT NULL DEFAULT 0,
        conflicts_found INTEGER NOT NULL DEFAULT 0,
        notes JSONB NOT NULL DEFAULT '{}'::jsonb
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.conflicts (
        conflict_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        conflict_key TEXT NOT NULL UNIQUE,
        conflict_type TEXT NOT NULL,
        severity TEXT NOT NULL CHECK (severity IN ('minor', 'major', 'critical')),
        score INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'reviewed', 'resolved', 'ignored')),
        source_doc_id TEXT NOT NULL,
        source_doc_slug TEXT NOT NULL,
        source_title_ar TEXT,
        target_doc_id TEXT,
        target_doc_slug TEXT,
        target_title_ar TEXT,
        source_version_id TEXT,
        target_version_id TEXT,
        source_section_id TEXT,
        target_section_id TEXT,
        summary TEXT NOT NULL,
        evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
        detector_version TEXT NOT NULL,
        detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        run_id UUID REFERENCES analysis.conflict_runs(run_id) ON DELETE SET NULL
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_analysis_conflicts_status_severity
        ON analysis.conflicts (status, severity, detected_at DESC);
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_analysis_conflicts_doc_lookup
        ON analysis.conflicts (source_doc_slug, target_doc_slug);
    """,
    """
    CREATE OR REPLACE FUNCTION authz.ensure_chat_partition_for(target_ts timestamptz)
    RETURNS void
    LANGUAGE plpgsql
    AS $$
    DECLARE
        month_start timestamptz := date_trunc('month', target_ts AT TIME ZONE 'UTC') AT TIME ZONE 'UTC';
        month_end timestamptz := month_start + interval '1 month';
        part_name text := format('chat_messages_%s', to_char(month_start, 'YYYY_MM'));
    BEGIN
        PERFORM pg_advisory_xact_lock(hashtext('authz.' || part_name));
        EXECUTE format(
            'CREATE TABLE IF NOT EXISTS authz.%I PARTITION OF authz.chat_messages FOR VALUES FROM (%L) TO (%L)',
            part_name,
            month_start,
            month_end
        );
    END;
    $$;
    """,
]


async def sync_runtime_schema(session: AsyncSession) -> None:
    for statement in SCHEMA_SQL:
        await session.execute(text(statement))

    for permission_code, description, resource_type, action_type in CANONICAL_PERMISSIONS:
        await session.execute(
            text(
                """
                INSERT INTO authz.permissions (permission_code, description, resource_type, action_type)
                VALUES (:permission_code, :description, :resource_type, :action_type)
                ON CONFLICT (permission_code) DO UPDATE
                SET description = EXCLUDED.description,
                    resource_type = EXCLUDED.resource_type,
                    action_type = EXCLUDED.action_type
                """
            ),
            {
                "permission_code": permission_code,
                "description": description,
                "resource_type": resource_type,
                "action_type": action_type,
            },
        )

    for role_code, permission_codes in ROLE_PERMISSIONS.items():
        await session.execute(
            text(
                """
                INSERT INTO authz.role_permissions (role_id, permission_id)
                SELECT r.role_id, p.permission_id
                FROM authz.roles r
                JOIN authz.permissions p ON p.permission_code = ANY(:permission_codes)
                WHERE r.role_code = :role_code
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {
                "role_code": role_code,
                "permission_codes": permission_codes,
            },
        )

    now = datetime.now(UTC)
    next_month = (now.replace(day=1, hour=0, minute=0, second=0, microsecond=0) + timedelta(days=32)).replace(day=1)
    await session.execute(text("SELECT authz.ensure_chat_partition_for(:ts)"), {"ts": now})
    await session.execute(text("SELECT authz.ensure_chat_partition_for(:ts)"), {"ts": next_month})
