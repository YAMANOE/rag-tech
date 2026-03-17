from __future__ import annotations

import asyncio
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_permissions
from app.auth.schemas import Principal
from app.db.postgres import get_db_session
from app.db.repository import log_audit
from app.legal_intelligence.decision_trace import record_decision_trace
from app.legal_intelligence.impact_engine import build_amendment_impact_analysis
from app.legal_intelligence.impact_repository import (
    get_amendment_impact_run,
    list_amendment_impact_law_history,
    persist_amendment_impact_run,
)
from app.legal_intelligence.legal_events import build_legal_event_snapshot, refresh_legal_event_snapshot

router = APIRouter(prefix="/api/v2/amendment-impact", tags=["v2-amendment-impact"])


class AnalyzeAmendmentImpactRequest(BaseModel):
    source_doc_slug: str = Field(min_length=1, max_length=255)
    as_of_date: date | None = None
    max_depth: int = Field(default=3, ge=1, le=5)
    include_speculative: bool = True


async def _get_open_conflict_pairs(db: AsyncSession) -> set[tuple[str, str]]:
    result = await db.execute(
        text(
            """
        SELECT source_doc_slug, target_doc_slug
        FROM analysis.conflicts
        WHERE status IN ('open', 'reviewed')
          AND target_doc_slug IS NOT NULL
        """
        )
    )
    return {
        (str(row.source_doc_slug), str(row.target_doc_slug))
        for row in result
        if row.source_doc_slug and row.target_doc_slug
    }


@router.post("/analyze")
async def analyze_amendment_impact(
    payload: AnalyzeAmendmentImpactRequest,
    principal: Principal = Depends(require_permissions("impact.analyze")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        snapshot = await asyncio.to_thread(build_legal_event_snapshot)
        snapshot_metrics = await refresh_legal_event_snapshot(db, snapshot)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to refresh legal event snapshot: {exc}",
        ) from exc

    conflict_pairs = await _get_open_conflict_pairs(db)
    try:
        analysis = await asyncio.to_thread(
            build_amendment_impact_analysis,
            payload.source_doc_slug,
            as_of_date=payload.as_of_date.isoformat() if payload.as_of_date else None,
            max_depth=payload.max_depth,
            include_speculative=payload.include_speculative,
            open_conflict_pairs=conflict_pairs,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Impact analysis failed: {exc}",
        ) from exc

    trace_id = await record_decision_trace(
        db,
        engine="amendment_impact",
        run_ref=None,
        input_snapshot=payload.model_dump(mode="json"),
        rules_applied=list(analysis.get("explainability", {}).get("rules_applied", [])),
        model_calls=[],
        evidence_refs=[{"kind": "impact_summary", "value": analysis.get("summary", {})}],
        final_decision={"summary": analysis.get("summary", {})},
        confidence_breakdown=analysis.get("confidence", {}),
        human_review_required=analysis.get("confidence", {}).get("overall", 0.0) < 0.55,
    )

    run_id = await persist_amendment_impact_run(
        db,
        source_doc_slug=payload.source_doc_slug,
        as_of_date=payload.as_of_date.isoformat() if payload.as_of_date else None,
        max_depth=payload.max_depth,
        include_speculative=payload.include_speculative,
        summary=analysis.get("summary", {}),
        metrics={
            **analysis.get("metrics", {}),
            "event_snapshot": snapshot_metrics,
        },
        impacts=list(analysis.get("impacts", [])),
        trace_id=trace_id,
    )

    await log_audit(
        db,
        user_id=principal.userId,
        action_code="v2.amendment_impact.analyze",
        entity_type="amendment_impact_run",
        entity_id=run_id,
        outcome="success",
        details={
            "source_doc_slug": payload.source_doc_slug,
            "total_impacts": analysis.get("summary", {}).get("total_impacts", 0),
        },
    )
    await db.commit()

    analysis["run_id"] = run_id
    analysis["explainability"]["trace_id"] = trace_id
    return analysis


@router.get("/runs/{run_id}")
async def get_amendment_impact_by_run(
    run_id: str = Path(min_length=1),
    _: Principal = Depends(require_permissions("impact.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    payload = await get_amendment_impact_run(db, run_id)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Impact run not found.")
    return payload


@router.get("/laws/{doc_slug}")
async def get_amendment_impact_by_law(
    doc_slug: str,
    limit: int = Query(default=25, ge=1, le=100),
    _: Principal = Depends(require_permissions("impact.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    return await list_amendment_impact_law_history(db, doc_slug, limit=limit)
