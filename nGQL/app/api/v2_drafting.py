from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_permissions
from app.auth.schemas import Principal
from app.db.postgres import get_db_session
from app.db.repository import log_audit
from app.legal_intelligence.decision_trace import record_decision_trace
from app.legal_intelligence.drafting import persist_draft_review, run_drafting_review

router = APIRouter(prefix="/api/v2/drafting", tags=["v2-drafting"])


class DraftReviewRequest(BaseModel):
    draft_text: str = Field(min_length=1, max_length=50000)
    title: str | None = Field(default=None, max_length=255)
    context_doc_slug: str | None = Field(default=None, max_length=255)


@router.post("/review", status_code=status.HTTP_200_OK)
async def review_draft(
    payload: DraftReviewRequest,
    principal: Principal = Depends(require_permissions("drafting.review")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    report = await run_drafting_review(
        draft_text=payload.draft_text,
        title=payload.title,
        context_doc_slug=payload.context_doc_slug,
    )
    trace_id = await record_decision_trace(
        db,
        engine="drafting_assistant",
        run_ref=None,
        input_snapshot=payload.model_dump(mode="json"),
        rules_applied=[
            {"rule": "overlap_detection"},
            {"rule": "ambiguity_detection"},
            {"rule": "missing_reference_detection"},
            {"rule": "terminology_consistency"},
        ],
        model_calls=[],
        evidence_refs=[{"kind": "retrieval_hits", "count": len(report.get("evidence", []))}],
        final_decision={"quality_score": report.get("quality_score", 0)},
        confidence_breakdown=report.get("confidence", {}),
        human_review_required=report.get("quality_score", 0) < 70,
    )
    report_with_source = {
        **report,
        "draft_text": payload.draft_text,
    }
    run_id = await persist_draft_review(db, run_payload=report_with_source, trace_id=trace_id)
    await log_audit(
        db,
        user_id=principal.userId,
        action_code="v2.drafting.review",
        entity_type="draft_review_run",
        entity_id=run_id,
        outcome="success",
        details={"quality_score": report.get("quality_score", 0)},
    )
    await db.commit()
    return {
        "run_id": run_id,
        **report,
        "explainability": {
            "trace_id": trace_id,
            "rules_applied": [
                {"rule": "overlap_detection"},
                {"rule": "ambiguity_detection"},
                {"rule": "missing_reference_detection"},
                {"rule": "terminology_consistency"},
            ],
            "model_steps": [],
            "inference_vs_explicit": {"explicit_text_evidence": True, "machine_inference": True},
        },
    }

