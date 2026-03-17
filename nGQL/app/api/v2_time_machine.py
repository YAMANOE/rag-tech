from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_permissions
from app.auth.schemas import Principal
from app.db.postgres import get_db_session
from app.db.repository import log_audit
from app.legal_intelligence.decision_trace import record_decision_trace
from app.legal_intelligence.time_machine import build_law_timeline, build_version_diff, resolve_as_of_version

router = APIRouter(prefix="/api/v2/time-machine", tags=["v2-time-machine"])


@router.get("/laws/{doc_slug}")
async def get_law_timeline(
    doc_slug: str,
    principal: Principal = Depends(require_permissions("timeline.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    try:
        timeline = build_law_timeline(doc_slug)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    trace_id = await record_decision_trace(
        db,
        engine="time_machine",
        run_ref=None,
        input_snapshot={"doc_slug": doc_slug},
        rules_applied=[{"rule": "timeline_event_materialization"}],
        model_calls=[],
        evidence_refs=[{"kind": "timeline_events", "count": len(timeline.get("events", []))}],
        final_decision={"versions": len(timeline.get("versions", []))},
        confidence_breakdown={"overall": 0.95},
        human_review_required=False,
    )
    await log_audit(
        db,
        user_id=principal.userId,
        action_code="v2.time_machine.timeline.read",
        entity_type="law",
        entity_id=doc_slug,
        outcome="success",
        details={"trace_id": trace_id},
    )
    await db.commit()
    return {
        **timeline,
        "explainability": {
            "trace_id": trace_id,
            "rules_applied": [{"rule": "timeline_event_materialization"}],
            "model_steps": [],
            "inference_vs_explicit": {"explicit_text_evidence": True, "machine_inference": False},
        },
    }


@router.get("/as-of")
async def get_as_of_state(
    doc_slug: str = Query(..., min_length=1),
    as_of_date: str = Query(..., min_length=10),
    principal: Principal = Depends(require_permissions("timeline.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    try:
        payload = resolve_as_of_version(doc_slug, as_of_date)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    await log_audit(
        db,
        user_id=principal.userId,
        action_code="v2.time_machine.as_of.read",
        entity_type="law",
        entity_id=doc_slug,
        outcome="success",
        details={"as_of_date": as_of_date},
    )
    await db.commit()
    return payload


@router.get("/diff")
async def get_version_diff(
    doc_slug: str = Query(..., min_length=1),
    from_version: str = Query(..., min_length=1),
    to_version: str = Query(..., min_length=1),
    context_lines: int = Query(default=2, ge=0, le=10),
    principal: Principal = Depends(require_permissions("timeline.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    try:
        payload = await build_version_diff(
            doc_slug=doc_slug,
            from_version_id=from_version,
            to_version_id=to_version,
            context_lines=context_lines,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    await log_audit(
        db,
        user_id=principal.userId,
        action_code="v2.time_machine.diff.read",
        entity_type="law",
        entity_id=doc_slug,
        outcome="success",
        details={"from_version": from_version, "to_version": to_version},
    )
    await db.commit()
    return payload

