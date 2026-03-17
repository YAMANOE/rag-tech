from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings


def _retry_status(attempt_count: int, max_retries: int) -> str:
    return "failed" if attempt_count >= max_retries else "retryable"


def _retry_at(attempt_count: int) -> datetime:
    delay_seconds = min(3600, 60 * (2 ** max(0, attempt_count - 1)))
    return datetime.now(UTC) + timedelta(seconds=delay_seconds)


def _failure_status(error_message: str, attempt_count: int) -> str:
    lowered = error_message.lower()
    if any(token in lowered for token in ("missing", "disabled", "no embedding models")):
        return "blocked"
    return _retry_status(attempt_count, settings.embedding_job_max_retries)


def enqueue_embedding_jobs_sync(job_payloads: Iterable[dict[str, Any]]) -> int:
    payloads = [payload for payload in job_payloads if payload.get("passage_id") and payload.get("content_hash")]
    if not payloads:
        return 0

    sql = """
        INSERT INTO analysis.embedding_jobs (
            passage_id,
            doc_slug,
            content_hash,
            normalized_text,
            status,
            attempt_count,
            next_retry_at,
            last_error,
            embedding_model,
            started_at,
            completed_at,
            updated_at
        )
        VALUES (
            %(passage_id)s,
            %(doc_slug)s,
            %(content_hash)s,
            %(normalized_text)s,
            'pending',
            0,
            NOW(),
            NULL,
            NULL,
            NULL,
            NULL,
            NOW()
        )
        ON CONFLICT (passage_id) DO UPDATE
        SET doc_slug = EXCLUDED.doc_slug,
            normalized_text = EXCLUDED.normalized_text,
            content_hash = EXCLUDED.content_hash,
            status = CASE
                WHEN analysis.embedding_jobs.content_hash = EXCLUDED.content_hash
                    AND analysis.embedding_jobs.status = 'completed'
                THEN analysis.embedding_jobs.status
                ELSE 'pending'
            END,
            attempt_count = CASE
                WHEN analysis.embedding_jobs.content_hash = EXCLUDED.content_hash
                    AND analysis.embedding_jobs.status = 'completed'
                THEN analysis.embedding_jobs.attempt_count
                ELSE 0
            END,
            next_retry_at = NOW(),
            last_error = NULL,
            embedding_model = CASE
                WHEN analysis.embedding_jobs.content_hash = EXCLUDED.content_hash
                    AND analysis.embedding_jobs.status = 'completed'
                THEN analysis.embedding_jobs.embedding_model
                ELSE NULL
            END,
            started_at = NULL,
            completed_at = CASE
                WHEN analysis.embedding_jobs.content_hash = EXCLUDED.content_hash
                    AND analysis.embedding_jobs.status = 'completed'
                THEN analysis.embedding_jobs.completed_at
                ELSE NULL
            END,
            updated_at = NOW()
        RETURNING status
    """

    enqueued = 0
    with psycopg.connect(settings.postgres_sync_dsn) as connection:
        with connection.cursor() as cursor:
            for payload in payloads:
                cursor.execute(sql, payload)
                row = cursor.fetchone()
                if row is None:
                    continue
                status = str(row[0])
                if status != "completed":
                    enqueued += 1
        connection.commit()
    return enqueued


def start_ingestion_run_sync(dataset: str, notes: dict[str, Any] | None = None) -> str:
    sql = """
        INSERT INTO analysis.ingestion_runs (dataset, status, notes)
        VALUES (%(dataset)s, 'running', %(notes)s::jsonb)
        RETURNING run_id::text
    """
    with psycopg.connect(settings.postgres_sync_dsn) as connection:
        with connection.cursor() as cursor:
            cursor.execute(sql, {"dataset": dataset, "notes": json.dumps(notes or {}, ensure_ascii=False)})
            run_id = cursor.fetchone()[0]
        connection.commit()
    return str(run_id)


def finish_ingestion_run_sync(
    run_id: str,
    *,
    counters: dict[str, Any],
    status: str,
    notes: dict[str, Any] | None = None,
) -> None:
    sql = """
        UPDATE analysis.ingestion_runs
        SET status = %(status)s,
            files_processed = %(files_processed)s,
            documents_processed = %(documents_processed)s,
            sections_processed = %(sections_processed)s,
            passages_created = %(passages_created)s,
            jobs_enqueued = %(jobs_enqueued)s,
            finished_at = NOW(),
            notes = %(notes)s::jsonb,
            updated_at = NOW()
        WHERE run_id = %(run_id)s::uuid
    """
    with psycopg.connect(settings.postgres_sync_dsn) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                sql,
                {
                    "run_id": run_id,
                    "status": status,
                    "files_processed": int(counters.get("files", 0)),
                    "documents_processed": int(counters.get("documents", 0)),
                    "sections_processed": int(counters.get("sections", 0)),
                    "passages_created": int(counters.get("passages", 0)),
                    "jobs_enqueued": int(counters.get("embedding_jobs_enqueued", 0)),
                    "notes": json.dumps(notes or {}, ensure_ascii=False),
                },
            )
        connection.commit()


def requeue_embedding_jobs_sync(*, doc_slug: str | None = None, completed_only: bool = False) -> int:
    where_clauses = []
    params: dict[str, Any] = {}
    if doc_slug:
        where_clauses.append("doc_slug = %(doc_slug)s")
        params["doc_slug"] = doc_slug
    if completed_only:
        where_clauses.append("status = 'completed'")

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    sql = f"""
        UPDATE analysis.embedding_jobs
        SET status = 'pending',
            attempt_count = 0,
            next_retry_at = NOW(),
            last_error = NULL,
            started_at = NULL,
            completed_at = NULL,
            updated_at = NOW()
        {where_sql}
    """
    with psycopg.connect(settings.postgres_sync_dsn) as connection:
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            updated = cursor.rowcount
        connection.commit()
    return int(updated)


async def claim_embedding_jobs(session: AsyncSession, *, limit: int) -> list[dict[str, Any]]:
    result = await session.execute(
        text(
            """
            WITH claimed AS (
                SELECT passage_id
                FROM analysis.embedding_jobs
                WHERE status IN ('pending', 'retryable')
                  AND next_retry_at <= NOW()
                ORDER BY updated_at ASC
                FOR UPDATE SKIP LOCKED
                LIMIT :limit
            )
            UPDATE analysis.embedding_jobs jobs
            SET status = 'processing',
                started_at = NOW(),
                updated_at = NOW(),
                attempt_count = jobs.attempt_count + 1
            FROM claimed
            WHERE jobs.passage_id = claimed.passage_id
            RETURNING jobs.passage_id, jobs.doc_slug, jobs.normalized_text, jobs.content_hash, jobs.attempt_count
            """
        ),
        {"limit": limit},
    )
    return [dict(row) for row in result.mappings().all()]


async def mark_embedding_jobs_completed(
    session: AsyncSession,
    *,
    completed: list[dict[str, Any]],
) -> None:
    if not completed:
        return
    for item in completed:
        await session.execute(
            text(
                """
                UPDATE analysis.embedding_jobs
                SET status = 'completed',
                    completed_at = NOW(),
                    embedding_model = :embedding_model,
                    last_error = NULL,
                    updated_at = NOW()
                WHERE passage_id = :passage_id
                  AND content_hash = :content_hash
                """
            ),
            item,
        )


async def mark_embedding_jobs_failed(
    session: AsyncSession,
    *,
    failed_jobs: list[dict[str, Any]],
    error_message: str,
) -> None:
    if not failed_jobs:
        return
    for item in failed_jobs:
        attempt_count = int(item.get("attempt_count", 1))
        status = _failure_status(error_message, attempt_count)
        next_retry_at = _retry_at(attempt_count)
        await session.execute(
            text(
                """
                UPDATE analysis.embedding_jobs
                SET status = :status,
                    next_retry_at = :next_retry_at,
                    last_error = :last_error,
                    updated_at = NOW()
                WHERE passage_id = :passage_id
                  AND content_hash = :content_hash
                """
            ),
            {
                "status": status,
                "next_retry_at": next_retry_at,
                "last_error": error_message[:2000],
                "passage_id": item["passage_id"],
                "content_hash": item["content_hash"],
            },
        )
