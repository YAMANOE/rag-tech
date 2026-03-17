from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_permissions
from app.auth.schemas import Principal
from app.db.postgres import get_db_session
from app.db.repository import log_audit
from app.legal_intelligence.conflicts_v2 import (
    analyze_and_persist_conflicts_v2,
    get_conflict_v2_explain,
    list_conflicts_v2,
)
from app.legal_intelligence.decision_trace import record_decision_trace

router = APIRouter(prefix="/api/v2/conflicts", tags=["v2-conflicts"])


@router.post("/analyze")
async def analyze_conflicts_v2(
    principal: Principal = Depends(require_permissions("conflict.v2.analyze")),
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    trace_id = await record_decision_trace(
        db,
        engine="conflict_v2",
        run_ref=None,
        input_snapshot={},
        rules_applied=[
            {"rule": "taxonomy_mapping"},
            {"rule": "resolution_principle_selection"},
        ],
        model_calls=[],
        evidence_refs=[],
        final_decision={"action": "rebuild_conflicts_v2"},
        confidence_breakdown={"overall": 0.78},
        human_review_required=True,
    )
    payload = await analyze_and_persist_conflicts_v2(db, trace_id=trace_id)
    await log_audit(
        db,
        user_id=principal.userId,
        action_code="v2.conflicts.analyze",
        entity_type="conflict_v2_run",
        entity_id=trace_id,
        outcome="success",
        details=payload,
    )
    await db.commit()
    return {
        **payload,
        "explainability": {
            "trace_id": trace_id,
            "rules_applied": [
                {"rule": "taxonomy_mapping"},
                {"rule": "resolution_principle_selection"},
            ],
            "model_steps": [],
            "inference_vs_explicit": {"explicit_text_evidence": True, "machine_inference": True},
        },
    }


@router.get("")
async def get_conflicts_v2(
    taxonomy: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    doc_slug: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    _: Principal = Depends(require_permissions("conflict.v2.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    rows = await list_conflicts_v2(db, taxonomy=taxonomy, severity=severity, doc_slug=doc_slug, limit=limit)
    return {"total": len(rows), "conflicts": rows}


@router.get("/{conflict_id}/explain")
async def explain_conflict_v2(
    conflict_id: str,
    _: Principal = Depends(require_permissions("conflict.v2.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    payload = await get_conflict_v2_explain(db, conflict_id)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conflict not found.")
    return payload

