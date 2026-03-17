from __future__ import annotations

from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession


async def persist_amendment_impact_run(
    session: AsyncSession,
    *,
    source_doc_slug: str,
    as_of_date: str | None,
    max_depth: int,
    include_speculative: bool,
    summary: dict[str, Any],
    metrics: dict[str, Any],
    impacts: list[dict[str, Any]],
    trace_id: str | None,
) -> str:
    run_stmt = text(
        """
        INSERT INTO analysis.amendment_impact_runs (
            source_doc_slug,
            as_of_date,
            max_depth,
            include_speculative,
            status,
            summary,
            metrics,
            trace_id
        )
        VALUES (
            :source_doc_slug,
            :as_of_date,
            :max_depth,
            :include_speculative,
            'completed',
            :summary,
            :metrics,
            :trace_id
        )
        RETURNING run_id::text
        """
    ).bindparams(
        bindparam("summary", type_=JSONB),
        bindparam("metrics", type_=JSONB),
    )
    run_result = await session.execute(
        run_stmt,
        {
            "source_doc_slug": source_doc_slug,
            "as_of_date": as_of_date,
            "max_depth": int(max_depth),
            "include_speculative": bool(include_speculative),
            "summary": summary,
            "metrics": metrics,
            "trace_id": trace_id,
        },
    )
    run_id = str(run_result.scalar_one())

    impact_stmt = text(
        """
        INSERT INTO analysis.amendment_impacts (
            run_id,
            source_doc_slug,
            target_doc_slug,
            target_section_id,
            impact_type,
            severity,
            impact_score,
            confidence,
            affected_sectors,
            stakeholders,
            reasoning_text,
            evidence_refs,
            review_recommendation
        )
        VALUES (
            :run_id,
            :source_doc_slug,
            :target_doc_slug,
            :target_section_id,
            :impact_type,
            :severity,
            :impact_score,
            :confidence,
            :affected_sectors,
            :stakeholders,
            :reasoning_text,
            :evidence_refs,
            :review_recommendation
        )
        RETURNING impact_id::text
        """
    ).bindparams(
        bindparam("affected_sectors", type_=JSONB),
        bindparam("stakeholders", type_=JSONB),
        bindparam("evidence_refs", type_=JSONB),
    )

    evidence_stmt = text(
        """
        INSERT INTO analysis.amendment_impact_evidence (
            impact_id,
            evidence_type,
            source_ref,
            payload
        )
        VALUES (
            :impact_id,
            :evidence_type,
            :source_ref,
            :payload
        )
        """
    ).bindparams(bindparam("payload", type_=JSONB))

    for row in impacts:
        impact_result = await session.execute(
            impact_stmt,
            {
                "run_id": run_id,
                "source_doc_slug": source_doc_slug,
                "target_doc_slug": row.get("target_doc_slug"),
                "target_section_id": row.get("target_section_id"),
                "impact_type": row.get("impact_type"),
                "severity": row.get("severity"),
                "impact_score": float(row.get("impact_score", 0.0)),
                "confidence": float(row.get("confidence", 0.0)),
                "affected_sectors": row.get("affected_sectors", []),
                "stakeholders": row.get("stakeholders", []),
                "reasoning_text": row.get("reasoning_text", ""),
                "evidence_refs": row.get("evidence_refs", []),
                "review_recommendation": row.get("review_recommendation", ""),
            },
        )
        impact_id = str(impact_result.scalar_one())
        for evidence in row.get("evidence_refs", []) if isinstance(row.get("evidence_refs", []), list) else []:
            await session.execute(
                evidence_stmt,
                {
                    "impact_id": impact_id,
                    "evidence_type": str(evidence.get("kind", "generic")),
                    "source_ref": str(evidence.get("source_doc_slug", source_doc_slug)),
                    "payload": evidence,
                },
            )

    return run_id


def _row_to_impact_payload(row: Any) -> dict[str, Any]:
    return {
        "impact_id": str(row["impact_id"]),
        "target_doc_slug": str(row["target_doc_slug"]),
        "target_section_id": str(row["target_section_id"] or "") or None,
        "impact_type": str(row["impact_type"]),
        "severity": str(row["severity"]),
        "impact_score": float(row["impact_score"]),
        "confidence": float(row["confidence"]),
        "affected_sectors": list(row["affected_sectors"] or []),
        "stakeholders": list(row["stakeholders"] or []),
        "reasoning_text": str(row["reasoning_text"]),
        "evidence_refs": list(row["evidence_refs"] or []),
        "review_recommendation": str(row["review_recommendation"]),
        "created_at": row["created_at"].isoformat(),
    }


async def get_amendment_impact_run(session: AsyncSession, run_id: str) -> dict[str, Any] | None:
    run_result = await session.execute(
        text(
            """
            SELECT
                run_id::text AS run_id,
                source_doc_slug,
                as_of_date,
                max_depth,
                include_speculative,
                status,
                summary,
                metrics,
                trace_id::text AS trace_id,
                started_at,
                finished_at
            FROM analysis.amendment_impact_runs
            WHERE run_id = :run_id
            LIMIT 1
            """
        ),
        {"run_id": run_id},
    )
    run_row = run_result.mappings().first()
    if run_row is None:
        return None

    impacts_result = await session.execute(
        text(
            """
            SELECT *
            FROM analysis.amendment_impacts
            WHERE run_id = :run_id
            ORDER BY impact_score DESC, confidence DESC, created_at DESC
            """
        ),
        {"run_id": run_id},
    )
    impacts = [_row_to_impact_payload(row) for row in impacts_result.mappings().all()]
    return {
        "run_id": str(run_row["run_id"]),
        "source_doc_slug": str(run_row["source_doc_slug"]),
        "as_of_date": run_row["as_of_date"].isoformat() if run_row["as_of_date"] else None,
        "max_depth": int(run_row["max_depth"]),
        "include_speculative": bool(run_row["include_speculative"]),
        "status": str(run_row["status"]),
        "summary": dict(run_row["summary"] or {}),
        "metrics": dict(run_row["metrics"] or {}),
        "trace_id": str(run_row["trace_id"] or "") or None,
        "started_at": run_row["started_at"].isoformat() if run_row["started_at"] else None,
        "finished_at": run_row["finished_at"].isoformat() if run_row["finished_at"] else None,
        "impacts": impacts,
    }


async def list_amendment_impact_law_history(session: AsyncSession, doc_slug: str, limit: int = 25) -> dict[str, Any]:
    runs_result = await session.execute(
        text(
            """
            SELECT
                run_id::text AS run_id,
                source_doc_slug,
                as_of_date,
                max_depth,
                include_speculative,
                summary,
                metrics,
                trace_id::text AS trace_id,
                started_at
            FROM analysis.amendment_impact_runs
            WHERE source_doc_slug = :doc_slug
            ORDER BY started_at DESC
            LIMIT :limit
            """
        ),
        {"doc_slug": doc_slug, "limit": max(1, min(100, int(limit)))},
    )
    run_rows = runs_result.mappings().all()

    impacts_result = await session.execute(
        text(
            """
            SELECT *
            FROM analysis.amendment_impacts
            WHERE source_doc_slug = :doc_slug OR target_doc_slug = :doc_slug
            ORDER BY created_at DESC
            LIMIT :limit
            """
        ),
        {"doc_slug": doc_slug, "limit": max(1, min(500, int(limit) * 10))},
    )
    impact_rows = impacts_result.mappings().all()
    return {
        "doc_slug": doc_slug,
        "runs": [
            {
                "run_id": str(row["run_id"]),
                "source_doc_slug": str(row["source_doc_slug"]),
                "as_of_date": row["as_of_date"].isoformat() if row["as_of_date"] else None,
                "max_depth": int(row["max_depth"]),
                "include_speculative": bool(row["include_speculative"]),
                "summary": dict(row["summary"] or {}),
                "metrics": dict(row["metrics"] or {}),
                "trace_id": str(row["trace_id"] or "") or None,
                "started_at": row["started_at"].isoformat() if row["started_at"] else None,
            }
            for row in run_rows
        ],
        "impacts": [_row_to_impact_payload(row) for row in impact_rows],
    }

