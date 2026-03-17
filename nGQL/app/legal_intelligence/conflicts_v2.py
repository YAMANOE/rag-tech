from __future__ import annotations

from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from app.conflicts.engine import DETECTOR_VERSION as CONFLICT_V1_DETECTOR_VERSION
from app.conflicts.engine import build_conflicts


CONFLICT_TAXONOMY_MAP = {
    "contradictory_relation_pair": "explicit_conflict",
    "supersession_overlap": "temporal_conflict",
    "version_overlap": "temporal_conflict",
    "circular_relation": "implicit_conflict",
    "missing_legal_basis_link": "hierarchical_conflict",
    "orphan_reference_target": "implicit_conflict",
    "structural_orphan_version": "procedural_conflict",
    "duplicate_identity": "general_vs_specific_conflict",
}


def _resolution_principle(conflict_type: str, severity: str) -> tuple[str, str]:
    if conflict_type in {"supersession_overlap", "version_overlap"}:
        return "lex_posterior", "Later valid legal norm generally overrides earlier one when scope overlaps."
    if conflict_type in {"missing_legal_basis_link"}:
        return "lex_superior", "Lower norm should align with its legal basis in higher-level norm."
    if conflict_type in {"duplicate_identity"}:
        return "lex_specialis", "Specialized provision may prevail over general provision for same matter."
    if severity == "critical":
        return "human_review", "Potential high-risk conflict requires formal legal review."
    return "scope_separation", "Potential conflict may be resolved by domain/scope separation."


async def analyze_and_persist_conflicts_v2(
    session: AsyncSession,
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    conflicts, metrics = build_conflicts()
    await session.execute(text("DELETE FROM analysis.conflict_resolution_candidates"))
    await session.execute(text("DELETE FROM analysis.conflict_explanations"))
    await session.execute(text("DELETE FROM analysis.conflict_records_v2"))

    insert_conflict = text(
        """
        INSERT INTO analysis.conflict_records_v2 (
            source_conflict_key,
            conflict_taxonomy,
            severity,
            confidence,
            source_doc_slug,
            target_doc_slug,
            source_section_id,
            target_section_id,
            explanation_summary,
            evidence_refs,
            resolution_principle,
            trace_id
        )
        VALUES (
            :source_conflict_key,
            :conflict_taxonomy,
            :severity,
            :confidence,
            :source_doc_slug,
            :target_doc_slug,
            :source_section_id,
            :target_section_id,
            :explanation_summary,
            :evidence_refs,
            :resolution_principle,
            :trace_id
        )
        RETURNING conflict_id::text
        """
    ).bindparams(bindparam("evidence_refs", type_=JSONB))

    insert_explanation = text(
        """
        INSERT INTO analysis.conflict_explanations (
            conflict_id,
            trace_id,
            explanation_text,
            resolution_principle,
            rationale_json
        )
        VALUES (
            :conflict_id,
            :trace_id,
            :explanation_text,
            :resolution_principle,
            :rationale_json
        )
        """
    ).bindparams(bindparam("rationale_json", type_=JSONB))

    insert_candidate = text(
        """
        INSERT INTO analysis.conflict_resolution_candidates (
            conflict_id,
            principle,
            confidence,
            explanation,
            is_recommended
        )
        VALUES (
            :conflict_id,
            :principle,
            :confidence,
            :explanation,
            :is_recommended
        )
        """
    )

    inserted = 0
    for conflict in conflicts:
        conflict_type = str(conflict.get("conflict_type", ""))
        taxonomy = CONFLICT_TAXONOMY_MAP.get(conflict_type, "implicit_conflict")
        severity = str(conflict.get("severity", "major"))
        score = float(conflict.get("score", 0))
        confidence = max(0.10, min(0.99, score / 100.0))
        principle, rationale = _resolution_principle(conflict_type, severity)
        conflict_result = await session.execute(
            insert_conflict,
            {
                "source_conflict_key": str(conflict.get("conflict_key", "")),
                "conflict_taxonomy": taxonomy,
                "severity": severity,
                "confidence": confidence,
                "source_doc_slug": str(conflict.get("source_doc_slug", "")),
                "target_doc_slug": str(conflict.get("target_doc_slug", "")) or None,
                "source_section_id": str(conflict.get("source_section_id", "")) or None,
                "target_section_id": str(conflict.get("target_section_id", "")) or None,
                "explanation_summary": str(conflict.get("summary", "")),
                "evidence_refs": conflict.get("evidence", []),
                "resolution_principle": principle,
                "trace_id": trace_id,
            },
        )
        conflict_id = str(conflict_result.scalar_one())
        await session.execute(
            insert_explanation,
            {
                "conflict_id": conflict_id,
                "trace_id": trace_id,
                "explanation_text": str(conflict.get("summary", "")),
                "resolution_principle": principle,
                "rationale_json": {
                    "detector_version": CONFLICT_V1_DETECTOR_VERSION,
                    "mapped_taxonomy": taxonomy,
                    "source_conflict_type": conflict_type,
                    "rationale": rationale,
                },
            },
        )
        await session.execute(
            insert_candidate,
            {
                "conflict_id": conflict_id,
                "principle": principle,
                "confidence": confidence,
                "explanation": rationale,
                "is_recommended": True,
            },
        )
        inserted += 1

    return {
        "detector_version": f"{CONFLICT_V1_DETECTOR_VERSION}+taxonomy-v2",
        "conflicts_found": inserted,
        "metrics": metrics,
    }


async def list_conflicts_v2(
    session: AsyncSession,
    *,
    taxonomy: str | None = None,
    severity: str | None = None,
    doc_slug: str | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    clauses = []
    params: dict[str, Any] = {"limit": max(1, min(1000, int(limit)))}
    if taxonomy:
        clauses.append("conflict_taxonomy = :taxonomy")
        params["taxonomy"] = taxonomy
    if severity:
        clauses.append("severity = :severity")
        params["severity"] = severity
    if doc_slug:
        clauses.append("(source_doc_slug = :doc_slug OR target_doc_slug = :doc_slug)")
        params["doc_slug"] = doc_slug
    where_clause = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    result = await session.execute(
        text(
            f"""
            SELECT
                conflict_id::text AS conflict_id,
                source_conflict_key,
                conflict_taxonomy,
                severity,
                confidence,
                source_doc_slug,
                target_doc_slug,
                source_section_id,
                target_section_id,
                explanation_summary,
                evidence_refs,
                resolution_principle,
                trace_id::text AS trace_id,
                created_at
            FROM analysis.conflict_records_v2
            {where_clause}
            ORDER BY confidence DESC, created_at DESC
            LIMIT :limit
            """
        ),
        params,
    )
    rows = result.mappings().all()
    return [
        {
            "conflict_id": str(row["conflict_id"]),
            "source_conflict_key": str(row["source_conflict_key"]),
            "conflict_taxonomy": str(row["conflict_taxonomy"]),
            "severity": str(row["severity"]),
            "confidence": float(row["confidence"]),
            "source_doc_slug": str(row["source_doc_slug"]),
            "target_doc_slug": str(row["target_doc_slug"] or "") or None,
            "source_section_id": str(row["source_section_id"] or "") or None,
            "target_section_id": str(row["target_section_id"] or "") or None,
            "explanation_summary": str(row["explanation_summary"]),
            "evidence_refs": list(row["evidence_refs"] or []),
            "resolution_principle": str(row["resolution_principle"]),
            "trace_id": str(row["trace_id"] or "") or None,
            "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        }
        for row in rows
    ]


async def get_conflict_v2_explain(session: AsyncSession, conflict_id: str) -> dict[str, Any] | None:
    result = await session.execute(
        text(
            """
            SELECT
                c.conflict_id::text AS conflict_id,
                c.conflict_taxonomy,
                c.severity,
                c.confidence,
                c.source_doc_slug,
                c.target_doc_slug,
                c.explanation_summary,
                c.evidence_refs,
                c.resolution_principle,
                c.trace_id::text AS trace_id,
                e.explanation_text,
                e.rationale_json
            FROM analysis.conflict_records_v2 c
            LEFT JOIN analysis.conflict_explanations e ON e.conflict_id = c.conflict_id
            WHERE c.conflict_id = :conflict_id
            LIMIT 1
            """
        ),
        {"conflict_id": conflict_id},
    )
    row = result.mappings().first()
    if row is None:
        return None
    return {
        "conflict_id": str(row["conflict_id"]),
        "conflict_taxonomy": str(row["conflict_taxonomy"]),
        "severity": str(row["severity"]),
        "confidence": float(row["confidence"]),
        "source_doc_slug": str(row["source_doc_slug"]),
        "target_doc_slug": str(row["target_doc_slug"] or "") or None,
        "explanation_summary": str(row["explanation_summary"]),
        "evidence_refs": list(row["evidence_refs"] or []),
        "resolution_principle": str(row["resolution_principle"]),
        "trace_id": str(row["trace_id"] or "") or None,
        "explanation_text": str(row["explanation_text"] or row["explanation_summary"]),
        "rationale_json": dict(row["rationale_json"] or {}),
    }

