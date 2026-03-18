from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_permissions
from app.auth.schemas import Principal
from app.db.postgres import get_db_session
from app.db.repository import log_audit
from app.legal_intelligence.decision_trace import record_decision_trace
from app.legal_intelligence.obligations import (
    extract_obligations_pilot,
    list_obligations,
    persist_obligations,
    review_obligation,
)

router = APIRouter(prefix="/api/v2/obligations", tags=["v2-obligations"])


class ObligationExtractRequest(BaseModel):
    doc_slug: str | None = None
    max_documents: int = Field(default=25, ge=1, le=100)
    persist: bool = True


class ObligationReviewRequest(BaseModel):
    decision: str = Field(pattern="^(approve|override|needs_review)$")
    status: str | None = None
    notes: str | None = None
    overrides: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def normalize_legacy_status(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        if not data.get("decision") and data.get("status"):
            status_value = str(data.get("status", "")).strip().lower()
            mapping = {
                "approved": "approve",
                "approve": "approve",
                "overridden": "override",
                "override": "override",
                "rejected": "needs_review",
                "needs_review": "needs_review",
                "pending": "needs_review",
            }
            mapped = mapping.get(status_value)
            if mapped:
                data["decision"] = mapped
        return data


@router.post("/extract")
async def extract_obligations(
    payload: ObligationExtractRequest,
    principal: Principal = Depends(require_permissions("obligation.extract")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    result = await extract_obligations_pilot(doc_slug=payload.doc_slug, max_documents=payload.max_documents)

    trace_id = await record_decision_trace(
        db,
        engine="obligation_extraction",
        run_ref=None,
        input_snapshot=payload.model_dump(mode="json"),
        rules_applied=[
            {"rule": "commercial_pilot_filter"},
            {"rule": "obligation_pattern_detection"},
            {"rule": "deadline_penalty_authority_slot_fill"},
        ],
        model_calls=[],
        evidence_refs=[{"kind": "obligations_count", "value": result.get("obligations_found", 0)}],
        final_decision={"scope": result.get("scope", "commercial_pilot")},
        confidence_breakdown={"overall": 0.72},
        human_review_required=True,
    )

    persisted = 0
    if payload.persist:
        persisted = await persist_obligations(db, list(result.get("obligations", [])))

    await log_audit(
        db,
        user_id=principal.userId,
        action_code="v2.obligations.extract",
        entity_type="obligation_batch",
        entity_id=result.get("scope", "commercial_pilot"),
        outcome="success",
        details={
            "obligations_found": result.get("obligations_found", 0),
            "persisted": persisted,
            "trace_id": trace_id,
        },
    )
    await db.commit()
    return {
        **result,
        "persisted": persisted,
        "explainability": {
            "trace_id": trace_id,
            "rules_applied": [
                {"rule": "commercial_pilot_filter"},
                {"rule": "pattern_slot_extraction"},
            ],
            "model_steps": [],
            "inference_vs_explicit": {
                "explicit_text_evidence": True,
                "machine_inference": True,
            },
        },
        "confidence": {"overall": 0.72, "components": {"rule_based_extraction": 0.85, "slot_completion": 0.60}},
    }


@router.get("")
async def get_obligations(
    doc_slug: str | None = Query(default=None),
    sector: str | None = Query(default=None),
    status_value: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=200, ge=1, le=1000),
    _: Principal = Depends(require_permissions("obligation.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    rows = await list_obligations(db, doc_slug=doc_slug, sector=sector, status=status_value, limit=limit)
    return {"total": len(rows), "obligations": rows}


@router.post("/{obligation_id}/review")
async def post_obligation_review(
    obligation_id: UUID,
    payload: ObligationReviewRequest,
    principal: Principal = Depends(require_permissions("obligation.review")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    ok = await review_obligation(
        db,
        obligation_id=str(obligation_id),
        reviewer_user_id=principal.userId,
        decision=payload.decision,
        notes=payload.notes,
        overrides=payload.overrides,
    )
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Obligation not found.")
    await log_audit(
        db,
        user_id=principal.userId,
        action_code="v2.obligations.review",
        entity_type="obligation",
        entity_id=str(obligation_id),
        outcome="success",
        details={"decision": payload.decision},
    )
    await db.commit()
    return {"success": True, "obligation_id": str(obligation_id), "decision": payload.decision}
