from __future__ import annotations

from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from app.legal_intelligence.drafting import run_drafting_review
from app.legal_intelligence.impact_engine import build_amendment_impact_analysis


async def run_what_if_simulation(
    *,
    proposal_text: str,
    mode: str,
    target_doc_slug: str | None,
    include_speculative: bool = True,
) -> dict[str, Any]:
    if not proposal_text.strip():
        raise ValueError("proposal_text is required.")

    drafting_report = await run_drafting_review(
        draft_text=proposal_text,
        title=f"Simulation-{mode}",
        context_doc_slug=target_doc_slug,
    )

    impact_report: dict[str, Any] | None = None
    if target_doc_slug:
        try:
            impact_report = build_amendment_impact_analysis(
                target_doc_slug,
                max_depth=3,
                include_speculative=include_speculative,
            )
        except Exception:
            impact_report = None

    findings: list[dict[str, Any]] = []
    for category in (
        ("conflict", drafting_report.get("conflict_findings", [])),
        ("overlap", drafting_report.get("overlap_findings", [])),
        ("terminology", drafting_report.get("terminology_findings", [])),
        ("structural", drafting_report.get("structural_findings", [])),
        ("missing_reference", drafting_report.get("missing_reference_findings", [])),
    ):
        label, rows = category
        for row in rows:
            findings.append(
                {
                    "category": label,
                    "severity": row.get("severity", "minor"),
                    "message": row.get("message", ""),
                    "doc_slug": row.get("doc_slug"),
                }
            )
    if impact_report:
        for impact in impact_report.get("impacts", [])[:20]:
            findings.append(
                {
                    "category": "impact",
                    "severity": impact.get("severity", "minor"),
                    "message": impact.get("reasoning_text", ""),
                    "doc_slug": impact.get("target_doc_slug"),
                }
            )

    recommended_reviewers = [
        "Legislative drafting committee",
        "Regulatory authority",
        "Legal policy unit",
    ]
    if target_doc_slug:
        recommended_reviewers.append(f"Domain owner for {target_doc_slug}")

    return {
        "mode": mode,
        "target_doc_slug": target_doc_slug,
        "summary": {
            "findings_count": len(findings),
            "quality_score": drafting_report.get("quality_score", 0),
            "impacted_laws": [impact.get("target_doc_slug") for impact in (impact_report or {}).get("impacts", [])[:12]],
        },
        "findings": findings,
        "drafting_report": drafting_report,
        "impact_report": impact_report,
        "recommended_reviewers": recommended_reviewers,
        "confidence": {
            "overall": max(0.1, min(0.95, 0.8 - (len(findings) * 0.01))),
            "components": {
                "drafting_checks": drafting_report.get("confidence", {}).get("overall", 0.0),
                "impact_engine": (impact_report or {}).get("confidence", {}).get("overall", 0.0),
            },
        },
    }


async def persist_simulation(
    session: AsyncSession,
    *,
    simulation_payload: dict[str, Any],
    proposal_text: str,
    trace_id: str | None = None,
) -> str:
    run_stmt = text(
        """
        INSERT INTO analysis.simulation_runs (
            trace_id,
            scenario_type,
            source_doc_slug,
            proposal_text,
            summary,
            confidence
        )
        VALUES (
            :trace_id,
            :scenario_type,
            :source_doc_slug,
            :proposal_text,
            :summary,
            :confidence
        )
        RETURNING run_id::text
        """
    ).bindparams(
        bindparam("summary", type_=JSONB),
        bindparam("confidence", type_=JSONB),
    )
    run_result = await session.execute(
        run_stmt,
        {
            "trace_id": trace_id,
            "scenario_type": simulation_payload.get("mode", "what_if"),
            "source_doc_slug": simulation_payload.get("target_doc_slug"),
            "proposal_text": proposal_text,
            "summary": simulation_payload.get("summary", {}),
            "confidence": simulation_payload.get("confidence", {}),
        },
    )
    run_id = str(run_result.scalar_one())

    finding_stmt = text(
        """
        INSERT INTO analysis.simulation_findings (
            run_id,
            finding_category,
            severity,
            finding_text,
            affected_doc_slug,
            evidence_refs
        )
        VALUES (
            :run_id,
            :finding_category,
            :severity,
            :finding_text,
            :affected_doc_slug,
            :evidence_refs
        )
        """
    ).bindparams(bindparam("evidence_refs", type_=JSONB))
    for finding in simulation_payload.get("findings", []):
        await session.execute(
            finding_stmt,
            {
                "run_id": run_id,
                "finding_category": finding.get("category", "other"),
                "severity": finding.get("severity", "minor"),
                "finding_text": finding.get("message", ""),
                "affected_doc_slug": finding.get("doc_slug"),
                "evidence_refs": [],
            },
        )

    recommendation_stmt = text(
        """
        INSERT INTO analysis.simulation_recommendations (
            run_id,
            recommendation_type,
            recommendation_text,
            priority
        )
        VALUES (
            :run_id,
            :recommendation_type,
            :recommendation_text,
            :priority
        )
        """
    )
    for index, reviewer in enumerate(simulation_payload.get("recommended_reviewers", []), start=1):
        await session.execute(
            recommendation_stmt,
            {
                "run_id": run_id,
                "recommendation_type": "review_entity",
                "recommendation_text": reviewer,
                "priority": index,
            },
        )

    return run_id

