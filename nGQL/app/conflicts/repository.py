from __future__ import annotations

import json
from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession


async def persist_conflicts(
    session: AsyncSession,
    *,
    conflicts: list[dict[str, Any]],
    detector_version: str,
    metrics: dict[str, int],
    scope: str = "full",
) -> dict[str, Any]:
    run_insert = text(
        """
        INSERT INTO analysis.conflict_runs (detector_version, scope, status, documents_scanned, conflicts_found, notes)
        VALUES (:detector_version, :scope, 'running', :documents_scanned, 0, :notes)
        RETURNING run_id::text
        """
    ).bindparams(bindparam("notes", type_=JSONB))
    run_result = await session.execute(
        run_insert,
        {
            "detector_version": detector_version,
            "scope": scope,
            "documents_scanned": metrics.get("documents", 0),
            "notes": metrics,
        },
    )
    run_id = str(run_result.scalar_one())

    await session.execute(text("DELETE FROM analysis.conflicts"))

    insert_stmt = text(
        """
        INSERT INTO analysis.conflicts (
            conflict_key,
            conflict_type,
            severity,
            score,
            status,
            source_doc_id,
            source_doc_slug,
            source_title_ar,
            target_doc_id,
            target_doc_slug,
            target_title_ar,
            source_version_id,
            target_version_id,
            source_section_id,
            target_section_id,
            summary,
            evidence,
            detector_version,
            run_id
        )
        VALUES (
            :conflict_key,
            :conflict_type,
            :severity,
            :score,
            :status,
            :source_doc_id,
            :source_doc_slug,
            :source_title_ar,
            :target_doc_id,
            :target_doc_slug,
            :target_title_ar,
            :source_version_id,
            :target_version_id,
            :source_section_id,
            :target_section_id,
            :summary,
            :evidence,
            :detector_version,
            :run_id
        )
        """
    ).bindparams(bindparam("evidence", type_=JSONB))
    for conflict in conflicts:
        await session.execute(
            insert_stmt,
            {
                **conflict,
                "evidence": conflict.get("evidence", []),
                "run_id": run_id,
            },
        )

    await session.execute(
        text(
            """
            UPDATE analysis.conflict_runs
            SET status = 'completed',
                finished_at = NOW(),
                conflicts_found = :conflicts_found
            WHERE run_id = :run_id
            """
        ),
        {"run_id": run_id, "conflicts_found": len(conflicts)},
    )

    return {"runId": run_id, "count": len(conflicts)}


def _row_to_payload(row: Any) -> dict[str, Any]:
    target = None
    if row["target_doc_id"] or row["target_doc_slug"]:
        target = {
            "docId": str(row["target_doc_id"] or ""),
            "docSlug": str(row["target_doc_slug"] or ""),
            "titleAr": str(row["target_title_ar"] or "") or None,
        }
    evidence = row["evidence"] if isinstance(row["evidence"], list) else []
    return {
        "id": str(row["conflict_id"]),
        "type": str(row["conflict_type"]),
        "severity": str(row["severity"]),
        "score": int(row["score"]),
        "status": str(row["status"]),
        "source": {
            "docId": str(row["source_doc_id"]),
            "docSlug": str(row["source_doc_slug"]),
            "titleAr": str(row["source_title_ar"] or "") or None,
        },
        "target": target,
        "summary": str(row["summary"]),
        "evidence": evidence,
        "detectedAt": row["detected_at"].isoformat(),
    }


async def list_conflicts(
    session: AsyncSession,
    *,
    status: str | None = None,
    severity: str | None = None,
    conflict_type: str | None = None,
    doc_slug: str | None = None,
) -> list[dict[str, Any]]:
    clauses = []
    params: dict[str, Any] = {}
    if status:
        clauses.append("status = :status")
        params["status"] = status
    if severity:
        clauses.append("severity = :severity")
        params["severity"] = severity
    if conflict_type:
        clauses.append("conflict_type = :conflict_type")
        params["conflict_type"] = conflict_type
    if doc_slug:
        clauses.append("(source_doc_slug = :doc_slug OR target_doc_slug = :doc_slug)")
        params["doc_slug"] = doc_slug

    where_clause = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    result = await session.execute(
        text(
            f"""
            SELECT *
            FROM analysis.conflicts
            {where_clause}
            ORDER BY score DESC, detected_at DESC
            """
        ),
        params,
    )
    return [_row_to_payload(row) for row in result.mappings().all()]


async def build_conflict_graph(session: AsyncSession) -> dict[str, Any]:
    conflicts = await list_conflicts(session)
    nodes: dict[str, dict[str, Any]] = {}
    links: list[dict[str, Any]] = []
    severity_color = {"critical": "#ef4444", "major": "#f97316", "minor": "#eab308"}

    for conflict in conflicts:
        source = conflict["source"]
        target = conflict.get("target")
        nodes.setdefault(
            str(source["docSlug"]),
            {
                "id": str(source["docSlug"]),
                "label": source.get("titleAr") or source["docSlug"],
                "type": "regulation",
                "val": 14,
                "color": "#1d4ed8",
            },
        )
        if target:
            nodes.setdefault(
                str(target["docSlug"]),
                {
                    "id": str(target["docSlug"]),
                    "label": target.get("titleAr") or target["docSlug"],
                    "type": "regulation",
                    "val": 14,
                    "color": "#1d4ed8",
                },
            )
            links.append(
                {
                    "source": str(source["docSlug"]),
                    "target": str(target["docSlug"]),
                    "severity": conflict["severity"],
                    "label": conflict["type"],
                    "color": severity_color.get(str(conflict["severity"]), "#94a3b8"),
                }
            )

    return {"nodes": list(nodes.values()), "links": links}
