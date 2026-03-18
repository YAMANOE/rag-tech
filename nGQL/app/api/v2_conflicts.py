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
from app.legal_intelligence.legislation_search import search_legislation_documents
from app.legal_intelligence.conflicts_v2 import (
    analyze_and_persist_conflicts_v2,
    get_conflict_v2_explain,
    list_conflicts_v2,
)
from app.legal_intelligence.decision_trace import record_decision_trace
from app.nebula.retrieval import list_all_documents

router = APIRouter(prefix="/api/v2/conflicts", tags=["v2-conflicts"])


class ConflictsAnalyzeRequest(BaseModel):
    doc_slug_a: str | None = Field(default=None, min_length=1, max_length=255)
    doc_slug_b: str | None = Field(default=None, min_length=1, max_length=255)
    source_doc_slug: str | None = Field(default=None, min_length=1, max_length=255)
    target_doc_slug: str | None = Field(default=None, min_length=1, max_length=255)

    @model_validator(mode="before")
    @classmethod
    def normalize_legacy_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        if not data.get("doc_slug_a") and data.get("source_doc_slug"):
            data["doc_slug_a"] = data["source_doc_slug"]
        if not data.get("doc_slug_b") and data.get("target_doc_slug"):
            data["doc_slug_b"] = data["target_doc_slug"]
        return data


async def _resolve_doc_slug(value: str) -> str:
    matches = search_legislation_documents(docs=await list_all_documents(), query=value, limit=1)
    if not matches:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown law or identifier: {value}")
    return matches[0].doc_slug


@router.post("/analyze")
async def analyze_conflicts_v2(
    payload: ConflictsAnalyzeRequest | None = None,
    principal: Principal = Depends(require_permissions("conflict.v2.analyze")),
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    requested_a = payload.doc_slug_a if payload else None
    requested_b = payload.doc_slug_b if payload else None
    resolved_a = await _resolve_doc_slug(requested_a) if requested_a else None
    resolved_b = await _resolve_doc_slug(requested_b) if requested_b else None

    trace_id = await record_decision_trace(
        db,
        engine="conflict_v2",
        run_ref=None,
        input_snapshot={
            "doc_slug_a": requested_a,
            "doc_slug_b": requested_b,
            "resolved_doc_slug_a": resolved_a,
            "resolved_doc_slug_b": resolved_b,
        },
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
        details={
            **payload,
            "requested_scope": {
                "doc_slug_a": resolved_a,
                "doc_slug_b": resolved_b,
            },
        },
    )
    await db.commit()
    return {
        **payload,
        "requested_scope": {
            "doc_slug_a": resolved_a,
            "doc_slug_b": resolved_b,
        },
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
    conflict_id: UUID,
    _: Principal = Depends(require_permissions("conflict.v2.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    payload = await get_conflict_v2_explain(db, str(conflict_id))
    if payload is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conflict not found.")
    return payload
