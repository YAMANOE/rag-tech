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
    ("impact.read", "Read amendment impact analysis and history.", "metadata", "read"),
    ("impact.analyze", "Run amendment impact analysis.", "metadata", "query"),
    ("timeline.read", "Read law/version time-machine timeline data.", "metadata", "read"),
    ("obligation.read", "Read extracted compliance obligations.", "metadata", "read"),
    ("obligation.extract", "Run obligation extraction pipeline for pilot scope.", "metadata", "create"),
    ("obligation.review", "Review and override extracted obligations.", "metadata", "approve"),
    ("conflict.v2.read", "Read conflict v2 taxonomy and explanations.", "conflict", "read"),
    ("conflict.v2.analyze", "Run conflict v2 analysis and taxonomy mapping.", "conflict", "query"),
    ("drafting.review", "Run legislative drafting assistant reviews.", "metadata", "query"),
    ("simulation.run", "Run what-if amendment simulations.", "metadata", "query"),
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
        "impact.read",
        "impact.analyze",
        "timeline.read",
        "obligation.read",
        "obligation.extract",
        "obligation.review",
        "conflict.v2.read",
        "conflict.v2.analyze",
        "drafting.review",
        "simulation.run",
        "user.read",
    ],
    "viewer": [
        "regulation.read",
        "assistant.query",
        "conflict.read",
        "impact.read",
        "timeline.read",
        "obligation.read",
        "conflict.v2.read",
    ],
}

SEEDED_AUTH_USERS = [
    {
        "email": "superadmin@regtech.gov.jo",
        "full_name": "Platform Super Admin",
        "password_hash": "scrypt$regtechsuperadminsalt$54b45d6a90e89cbf32865bf7cc17904475b1b9b97a818e117550d8e7c9550b9bcf2d1895ca0f7de08ebfda87d72775c8ef9dabbbb30714c2fc1f2fa6b1f94c91",
        "role_code": "super_admin",
    },
    {
        "email": "admin1@regtech.gov.jo",
        "full_name": "Platform Admin",
        "password_hash": "scrypt$regtechadminsalt$5071100433028975d86f62ac28d811b45f8450b94e0494f9d0b57d09fbc970244ded53888671bf68f68a2b826fdee1ce835812736cf4f23c3480088bbc90156d",
        "role_code": "admin",
    },
    {
        "email": "viewer1@regtech.gov.jo",
        "full_name": "Legal Analyst One",
        "password_hash": "scrypt$regtechvieweronesalt$5e8e36bb3e57a36836312d14410a9fa2686d6cc13c5107db01fc735db8aefbe374adcc0ddf4724644412e55d82a8df74760bc6ecc1cfa7adb68fcf1cb050d238",
        "role_code": "viewer",
    },
]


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
    CREATE TABLE IF NOT EXISTS analysis.embedding_jobs (
        job_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        passage_id TEXT NOT NULL UNIQUE,
        doc_slug TEXT NOT NULL,
        content_hash TEXT NOT NULL,
        normalized_text TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending', 'retryable', 'processing', 'completed', 'failed', 'blocked')),
        attempt_count INTEGER NOT NULL DEFAULT 0,
        next_retry_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        last_error TEXT,
        embedding_model TEXT,
        started_at TIMESTAMPTZ,
        completed_at TIMESTAMPTZ,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_embedding_jobs_status_retry
        ON analysis.embedding_jobs (status, next_retry_at, updated_at);
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_embedding_jobs_doc_slug
        ON analysis.embedding_jobs (doc_slug, updated_at DESC);
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.ingestion_runs (
        run_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        dataset TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'running'
            CHECK (status IN ('running', 'completed', 'partial', 'failed')),
        files_processed INTEGER NOT NULL DEFAULT 0,
        documents_processed INTEGER NOT NULL DEFAULT 0,
        sections_processed INTEGER NOT NULL DEFAULT 0,
        passages_created INTEGER NOT NULL DEFAULT 0,
        jobs_enqueued INTEGER NOT NULL DEFAULT 0,
        started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        finished_at TIMESTAMPTZ,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        notes JSONB NOT NULL DEFAULT '{}'::jsonb
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_ingestion_runs_started_at
        ON analysis.ingestion_runs (started_at DESC);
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
    CREATE TABLE IF NOT EXISTS analysis.decision_traces (
        trace_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        engine TEXT NOT NULL,
        run_ref TEXT,
        input_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
        rules_applied JSONB NOT NULL DEFAULT '[]'::jsonb,
        model_calls JSONB NOT NULL DEFAULT '[]'::jsonb,
        evidence_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
        final_decision JSONB NOT NULL DEFAULT '{}'::jsonb,
        confidence_breakdown JSONB NOT NULL DEFAULT '{}'::jsonb,
        human_review_required BOOLEAN NOT NULL DEFAULT FALSE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_decision_traces_engine_created_at
        ON analysis.decision_traces (engine, created_at DESC);
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.legal_events (
        event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        event_type TEXT NOT NULL,
        doc_slug TEXT NOT NULL,
        version_id TEXT,
        article_id TEXT,
        event_date DATE,
        source_ref TEXT,
        payload JSONB NOT NULL DEFAULT '{}'::jsonb,
        confidence NUMERIC(5,4) NOT NULL DEFAULT 1.0,
        is_inferred BOOLEAN NOT NULL DEFAULT FALSE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_legal_events_doc_date
        ON analysis.legal_events (doc_slug, event_date);
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.validity_intervals (
        interval_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        doc_slug TEXT NOT NULL,
        version_id TEXT,
        article_id TEXT,
        valid_from DATE,
        valid_to DATE,
        is_current BOOLEAN NOT NULL DEFAULT FALSE,
        source_ref TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_validity_intervals_doc_range
        ON analysis.validity_intervals (doc_slug, valid_from, valid_to);
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.reference_links (
        link_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        source_doc_slug TEXT NOT NULL,
        source_article_id TEXT,
        target_doc_slug TEXT NOT NULL,
        target_article_id TEXT,
        link_type TEXT NOT NULL,
        confidence NUMERIC(5,4) NOT NULL DEFAULT 1.0,
        evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_reference_links_source_target
        ON analysis.reference_links (source_doc_slug, target_doc_slug, link_type);
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.amendment_impact_runs (
        run_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        source_doc_slug TEXT NOT NULL,
        as_of_date DATE,
        max_depth INTEGER NOT NULL DEFAULT 3,
        include_speculative BOOLEAN NOT NULL DEFAULT TRUE,
        status TEXT NOT NULL DEFAULT 'running'
            CHECK (status IN ('running', 'completed', 'failed')),
        summary JSONB NOT NULL DEFAULT '{}'::jsonb,
        metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
        trace_id UUID REFERENCES analysis.decision_traces(trace_id) ON DELETE SET NULL,
        started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        finished_at TIMESTAMPTZ
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_amendment_impact_runs_doc_started
        ON analysis.amendment_impact_runs (source_doc_slug, started_at DESC);
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.amendment_impacts (
        impact_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        run_id UUID NOT NULL REFERENCES analysis.amendment_impact_runs(run_id) ON DELETE CASCADE,
        source_doc_slug TEXT NOT NULL,
        target_doc_slug TEXT NOT NULL,
        target_section_id TEXT,
        impact_type TEXT NOT NULL CHECK (impact_type IN ('direct', 'indirect', 'speculative')),
        severity TEXT NOT NULL CHECK (severity IN ('minor', 'major', 'critical')),
        impact_score NUMERIC(6,5) NOT NULL,
        confidence NUMERIC(6,5) NOT NULL,
        affected_sectors JSONB NOT NULL DEFAULT '[]'::jsonb,
        stakeholders JSONB NOT NULL DEFAULT '[]'::jsonb,
        reasoning_text TEXT NOT NULL,
        evidence_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
        review_recommendation TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_amendment_impacts_run_score
        ON analysis.amendment_impacts (run_id, impact_score DESC);
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.amendment_impact_evidence (
        evidence_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        impact_id UUID NOT NULL REFERENCES analysis.amendment_impacts(impact_id) ON DELETE CASCADE,
        evidence_type TEXT NOT NULL,
        source_ref TEXT,
        payload JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_amendment_impact_evidence_impact
        ON analysis.amendment_impact_evidence (impact_id, created_at DESC);
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.obligation_records (
        obligation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        doc_slug TEXT NOT NULL,
        section_id TEXT NOT NULL,
        obligation_text TEXT NOT NULL,
        obligated_party TEXT,
        deadline_text TEXT,
        penalty_text TEXT,
        regulator_text TEXT,
        required_documents JSONB NOT NULL DEFAULT '[]'::jsonb,
        exceptions_text TEXT,
        conditions_text TEXT,
        sector TEXT,
        confidence NUMERIC(6,5) NOT NULL DEFAULT 0.5,
        evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
        status TEXT NOT NULL DEFAULT 'review_required'
            CHECK (status IN ('draft', 'published', 'review_required', 'overridden')),
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        UNIQUE (doc_slug, section_id, obligation_text)
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_obligation_records_sector_status
        ON analysis.obligation_records (sector, status, confidence DESC);
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.obligation_reviews (
        review_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        obligation_id UUID NOT NULL REFERENCES analysis.obligation_records(obligation_id) ON DELETE CASCADE,
        reviewer_user_id UUID REFERENCES authz.users(user_id) ON DELETE SET NULL,
        decision TEXT NOT NULL CHECK (decision IN ('approve', 'override', 'needs_review')),
        notes TEXT,
        overrides JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.obligation_change_alerts (
        alert_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        obligation_id UUID NOT NULL REFERENCES analysis.obligation_records(obligation_id) ON DELETE CASCADE,
        change_type TEXT NOT NULL,
        message TEXT NOT NULL,
        is_read BOOLEAN NOT NULL DEFAULT FALSE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.conflict_records_v2 (
        conflict_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        source_conflict_key TEXT NOT NULL,
        conflict_taxonomy TEXT NOT NULL,
        severity TEXT NOT NULL CHECK (severity IN ('minor', 'major', 'critical')),
        confidence NUMERIC(6,5) NOT NULL,
        source_doc_slug TEXT NOT NULL,
        target_doc_slug TEXT,
        source_section_id TEXT,
        target_section_id TEXT,
        explanation_summary TEXT NOT NULL,
        evidence_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
        resolution_principle TEXT NOT NULL,
        trace_id UUID REFERENCES analysis.decision_traces(trace_id) ON DELETE SET NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_conflict_records_v2_lookup
        ON analysis.conflict_records_v2 (conflict_taxonomy, severity, confidence DESC);
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.conflict_explanations (
        explanation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        conflict_id UUID NOT NULL REFERENCES analysis.conflict_records_v2(conflict_id) ON DELETE CASCADE,
        trace_id UUID REFERENCES analysis.decision_traces(trace_id) ON DELETE SET NULL,
        explanation_text TEXT NOT NULL,
        resolution_principle TEXT NOT NULL,
        rationale_json JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.conflict_resolution_candidates (
        candidate_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        conflict_id UUID NOT NULL REFERENCES analysis.conflict_records_v2(conflict_id) ON DELETE CASCADE,
        principle TEXT NOT NULL,
        confidence NUMERIC(6,5) NOT NULL,
        explanation TEXT NOT NULL,
        is_recommended BOOLEAN NOT NULL DEFAULT FALSE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.draft_review_runs (
        run_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        trace_id UUID REFERENCES analysis.decision_traces(trace_id) ON DELETE SET NULL,
        source_doc_slug TEXT,
        draft_text TEXT NOT NULL,
        quality_score INTEGER NOT NULL,
        summary JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.draft_review_findings (
        finding_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        run_id UUID NOT NULL REFERENCES analysis.draft_review_runs(run_id) ON DELETE CASCADE,
        finding_category TEXT NOT NULL,
        severity TEXT NOT NULL CHECK (severity IN ('minor', 'major', 'critical')),
        finding_text TEXT NOT NULL,
        cited_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
        recommendation TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.simulation_runs (
        run_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        trace_id UUID REFERENCES analysis.decision_traces(trace_id) ON DELETE SET NULL,
        scenario_type TEXT NOT NULL,
        source_doc_slug TEXT,
        proposal_text TEXT NOT NULL,
        summary JSONB NOT NULL DEFAULT '{}'::jsonb,
        confidence JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.simulation_findings (
        finding_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        run_id UUID NOT NULL REFERENCES analysis.simulation_runs(run_id) ON DELETE CASCADE,
        finding_category TEXT NOT NULL,
        severity TEXT NOT NULL CHECK (severity IN ('minor', 'major', 'critical')),
        finding_text TEXT NOT NULL,
        affected_doc_slug TEXT,
        evidence_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis.simulation_recommendations (
        recommendation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        run_id UUID NOT NULL REFERENCES analysis.simulation_runs(run_id) ON DELETE CASCADE,
        recommendation_type TEXT NOT NULL,
        recommendation_text TEXT NOT NULL,
        priority INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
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


async def _ensure_seed_auth_users(session: AsyncSession) -> None:
    for seeded_user in SEEDED_AUTH_USERS:
        await session.execute(
            text(
                """
                INSERT INTO authz.users (email, password_hash, full_name, email_verified_at, is_active, is_deleted)
                VALUES (:email, :password_hash, :full_name, NOW(), TRUE, FALSE)
                ON CONFLICT (email) DO UPDATE
                SET
                    password_hash = EXCLUDED.password_hash,
                    full_name = EXCLUDED.full_name,
                    is_active = TRUE,
                    is_deleted = FALSE,
                    updated_at = NOW()
                """
            ),
            seeded_user,
        )

        await session.execute(
            text(
                """
                UPDATE authz.user_roles ur
                SET
                    revoked_at = NOW(),
                    revoked_by = ur.user_id
                FROM authz.users u
                JOIN authz.roles target_role ON target_role.role_code = :role_code
                WHERE ur.user_id = u.user_id
                  AND u.email = :email
                  AND ur.revoked_at IS NULL
                  AND ur.role_id <> target_role.role_id
                """
            ),
            seeded_user,
        )

        await session.execute(
            text(
                """
                INSERT INTO authz.user_roles (user_id, role_id, assigned_at, assignment_reason)
                SELECT
                    u.user_id,
                    r.role_id,
                    NOW(),
                    'Deterministic seed alignment'
                FROM authz.users u
                JOIN authz.roles r ON r.role_code = :role_code
                WHERE u.email = :email
                ON CONFLICT (user_id, role_id) DO UPDATE
                SET
                    revoked_at = NULL,
                    revoked_by = NULL,
                    assigned_at = NOW(),
                    assignment_reason = EXCLUDED.assignment_reason
                """
            ),
            seeded_user,
        )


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
                DELETE FROM authz.role_permissions rp
                USING authz.roles r, authz.permissions p
                WHERE rp.role_id = r.role_id
                  AND rp.permission_id = p.permission_id
                  AND r.role_code = :role_code
                  AND NOT (p.permission_code = ANY(:permission_codes))
                """
            ),
            {
                "role_code": role_code,
                "permission_codes": permission_codes,
            },
        )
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

    await _ensure_seed_auth_users(session)

    now = datetime.now(UTC)
    next_month = (now.replace(day=1, hour=0, minute=0, second=0, microsecond=0) + timedelta(days=32)).replace(day=1)
    await session.execute(text("SELECT authz.ensure_chat_partition_for(:ts)"), {"ts": now})
    await session.execute(text("SELECT authz.ensure_chat_partition_for(:ts)"), {"ts": next_month})
