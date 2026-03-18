from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.guardrails import clamp_conflict_count
from app.auth.dependencies import require_permissions
from app.auth.schemas import Principal
from app.db.postgres import get_db_session
from app.nebula.retrieval import list_all_documents

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.get("/stats")
async def dashboard_stats(
    _: Principal = Depends(require_permissions("user.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        documents = await list_all_documents()
    except Exception:
        documents = []

    counts_result = await db.execute(
        text(
            """
            SELECT
              (SELECT COUNT(*) FROM authz.users WHERE is_deleted = FALSE) AS total_users,
              (SELECT COUNT(*) FROM authz.users WHERE is_deleted = FALSE AND is_active = TRUE) AS active_users,
              (SELECT COUNT(*) FROM authz.chat_sessions) AS total_sessions,
              (SELECT COUNT(*) FROM authz.chat_sessions WHERE session_status = 'active') AS active_sessions,
              (SELECT COUNT(*) FROM authz.chat_messages) AS total_messages,
              (SELECT COUNT(*) FROM analysis.conflicts WHERE status IN ('open', 'reviewed')) AS open_conflicts,
              (SELECT COUNT(*) FROM analysis.conflicts WHERE status = 'resolved') AS resolved_conflicts,
              (SELECT COUNT(*) FROM authz.audit_logs WHERE event_timestamp >= NOW() - INTERVAL '7 days') AS recent_audit_count,
              (SELECT COUNT(*) FROM analysis.embedding_jobs) AS total_passages,
              (SELECT COUNT(*) FROM analysis.embedding_jobs WHERE status = 'completed') AS embedded_passages,
              (SELECT COUNT(*) FROM analysis.embedding_jobs WHERE status IN ('pending', 'retryable', 'processing', 'blocked')) AS pending_embedding_jobs,
              (SELECT COUNT(*) FROM analysis.embedding_jobs WHERE status = 'failed') AS failed_embedding_jobs,
              (
                SELECT COALESCE(AVG(NULLIF((details->>'latencyMs')::int, 0)), 0)
                FROM authz.audit_logs
                WHERE action_code IN ('assistant.query', 'assistant.query.stream')
              ) AS avg_latency_ms
            """
        )
    )
    counts = counts_result.mappings().one()

    latest_ingestion_result = await db.execute(
        text(
            """
            SELECT
              run_id::text AS run_id,
              dataset,
              status,
              files_processed,
              documents_processed,
              sections_processed,
              passages_created,
              jobs_enqueued,
              started_at,
              finished_at
            FROM analysis.ingestion_runs
            ORDER BY started_at DESC
            LIMIT 1
            """
        )
    )
    latest_ingestion = latest_ingestion_result.mappings().first()

    role_breakdown_result = await db.execute(
        text(
            """
            SELECT r.role_code, COUNT(DISTINCT ur.user_id)::int AS total
            FROM authz.roles r
            LEFT JOIN authz.user_roles ur
              ON ur.role_id = r.role_id
             AND ur.revoked_at IS NULL
            GROUP BY r.role_code
            ORDER BY r.role_code
            """
        )
    )

    conflict_status_result = await db.execute(
        text(
            """
            SELECT severity, COUNT(*)::int AS total
            FROM analysis.conflicts
            WHERE status IN ('open', 'reviewed')
            GROUP BY severity
            ORDER BY severity
            """
        )
    )

    assistant_volume_result = await db.execute(
        text(
            """
            SELECT to_char(day_bucket, 'YYYY-MM-DD') AS day, total
            FROM (
              SELECT date_trunc('day', event_timestamp) AS day_bucket, COUNT(*)::int AS total
              FROM authz.audit_logs
              WHERE action_code IN ('assistant.query', 'assistant.query.stream')
                AND event_timestamp >= NOW() - INTERVAL '7 days'
              GROUP BY day_bucket
            ) daily
            ORDER BY day_bucket
            """
        )
    )

    audit_volume_result = await db.execute(
        text(
            """
            SELECT to_char(day_bucket, 'YYYY-MM-DD') AS day, total
            FROM (
              SELECT date_trunc('day', event_timestamp) AS day_bucket, COUNT(*)::int AS total
              FROM authz.audit_logs
              WHERE event_timestamp >= NOW() - INTERVAL '7 days'
              GROUP BY day_bucket
            ) daily
            ORDER BY day_bucket
            """
        )
    )

    top_conflicts_result = await db.execute(
        text(
            """
            SELECT doc_slug, MAX(title_ar) AS title_ar, COUNT(*)::int AS total
            FROM (
              SELECT source_doc_slug AS doc_slug, source_title_ar AS title_ar
              FROM analysis.conflicts
              WHERE status IN ('open', 'reviewed')
              UNION ALL
              SELECT target_doc_slug AS doc_slug, target_title_ar AS title_ar
              FROM analysis.conflicts
              WHERE status IN ('open', 'reviewed')
                AND target_doc_slug IS NOT NULL
            ) items
            GROUP BY doc_slug
            ORDER BY total DESC, doc_slug
            LIMIT 5
            """
        )
    )

    recent_sync = max(
        [str(doc.get("publication_date", "") or "") for doc in documents if doc.get("publication_date")] or [""]
    )
    total_sessions = int(counts.get("total_sessions", counts.get("active_sessions", 0)) or 0)
    total_messages = int(counts.get("total_messages", 0) or 0)
    total_passages = int(counts["total_passages"] or 0)
    embedded_passages = int(counts["embedded_passages"] or 0)
    coverage_pct = round((embedded_passages / total_passages) * 100, 2) if total_passages else 0.0

    return {
        "overview": {
            "totalRegulations": len(documents),
            "totalDocuments": len(documents),
            "totalUsers": int(counts["total_users"] or 0),
            "activeUsers": int(counts["active_users"] or 0),
            "totalSessions": total_sessions,
            "activeSessions": int(counts["active_sessions"] or 0),
            "totalMessages": total_messages,
            "openConflicts": int(counts["open_conflicts"] or 0),
            "resolvedConflicts": int(counts["resolved_conflicts"] or 0),
            "recentAuditCount": int(counts["recent_audit_count"] or 0),
            "averageAssistantLatencyMs": float(counts["avg_latency_ms"] or 0),
            "lastSyncedAt": recent_sync,
        },
        "indexing": {
            "totalPassages": total_passages,
            "embeddedPassages": embedded_passages,
            "pendingJobs": int(counts["pending_embedding_jobs"] or 0),
            "failedJobs": int(counts["failed_embedding_jobs"] or 0),
            "coveragePercent": coverage_pct,
            "latestIngestionRun": (
                {
                    "runId": str(latest_ingestion["run_id"]),
                    "dataset": str(latest_ingestion["dataset"]),
                    "status": str(latest_ingestion["status"]),
                    "filesProcessed": int(latest_ingestion["files_processed"] or 0),
                    "documentsProcessed": int(latest_ingestion["documents_processed"] or 0),
                    "sectionsProcessed": int(latest_ingestion["sections_processed"] or 0),
                    "passagesCreated": int(latest_ingestion["passages_created"] or 0),
                    "jobsEnqueued": int(latest_ingestion["jobs_enqueued"] or 0),
                    "startedAt": latest_ingestion["started_at"].isoformat() if latest_ingestion["started_at"] else None,
                    "finishedAt": latest_ingestion["finished_at"].isoformat() if latest_ingestion["finished_at"] else None,
                }
                if latest_ingestion
                else None
            ),
        },
        "roleBreakdown": [
            {"role": str(row.role_code), "total": int(row.total)}
            for row in role_breakdown_result.mappings().all()
        ],
        "conflictsBySeverity": [
            {"severity": str(row.severity), "total": int(row.total)}
            for row in conflict_status_result.mappings().all()
        ],
        "assistantQueriesByDay": [
            {"day": str(row.day), "total": int(row.total)}
            for row in assistant_volume_result.mappings().all()
        ],
        "auditVolumeByDay": [
            {"day": str(row.day), "total": int(row.total)}
            for row in audit_volume_result.mappings().all()
        ],
        "topConflictDocuments": [
            {
                "docSlug": str(row.doc_slug),
                "titleAr": str(row.title_ar or row.doc_slug),
                "conflictCount": clamp_conflict_count(int(row.total)),
                "rawConflictCount": int(row.total),
            }
            for row in top_conflicts_result.mappings().all()
            if row.doc_slug
        ],
    }


@router.get("/recent-audits")
async def dashboard_recent_audits(
    limit: int = Query(default=5, ge=1, le=20),
    _: Principal = Depends(require_permissions("user.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    result = await db.execute(
        text(
            """
            SELECT
              audit_log_id::text AS audit_log_id,
              COALESCE(actor_user_id::text, 'system') AS user_id,
              action_code,
              entity_type,
              outcome,
              event_timestamp
            FROM authz.audit_logs
            ORDER BY event_timestamp DESC
            LIMIT :limit
            """
        ),
        {"limit": limit},
    )
    return {
        "audits": [
            {
                "id": str(row.audit_log_id),
                "userId": str(row.user_id),
                "actionCode": str(row.action_code),
                "resourceType": str(row.entity_type),
                "outcome": str(row.outcome),
                "createdAt": row.event_timestamp.isoformat(),
            }
            for row in result.mappings().all()
        ]
    }
