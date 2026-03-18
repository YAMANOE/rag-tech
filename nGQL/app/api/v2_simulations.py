from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_permissions
from app.auth.schemas import Principal
from app.db.postgres import get_db_session
from app.db.repository import log_audit
from app.legal_intelligence.decision_trace import record_decision_trace
from app.legal_intelligence.simulation import persist_simulation, run_what_if_simulation

router = APIRouter(prefix="/api/v2/simulations", tags=["v2-simulations"])


class WhatIfSimulationRequest(BaseModel):
    proposal_text: str = Field(min_length=1, max_length=50000)
    scenario: str | None = Field(default=None, min_length=1, max_length=50000)
    mode: Literal["amendment", "replacement", "fragment", "clause"] = "amendment"
    target_doc_slug: str | None = Field(default=None, max_length=255)
    include_speculative: bool = True
    affected_laws: list[str] = Field(default_factory=list)
    changes: list[dict[str, Any]] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def normalize_legacy_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        if not data.get("proposal_text") and data.get("scenario"):
            data["proposal_text"] = data["scenario"]
        return data


@router.post("/what-if")
async def run_what_if(
    payload: WhatIfSimulationRequest,
    principal: Principal = Depends(require_permissions("simulation.run")),
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    simulation = await run_what_if_simulation(
        proposal_text=payload.proposal_text,
        mode=payload.mode,
        target_doc_slug=payload.target_doc_slug,
        include_speculative=payload.include_speculative,
    )
    trace_id = await record_decision_trace(
        db,
        engine="what_if_simulation",
        run_ref=None,
        input_snapshot=payload.model_dump(mode="json"),
        rules_applied=[
            {"rule": "drafting_review_merge"},
            {"rule": "impact_engine_projection"},
            {"rule": "review_recommendation_selection"},
        ],
        model_calls=[],
        evidence_refs=[{"kind": "simulation_findings", "count": len(simulation.get("findings", []))}],
        final_decision=simulation.get("summary", {}),
        confidence_breakdown=simulation.get("confidence", {}),
        human_review_required=True,
    )
    run_id = await persist_simulation(
        db,
        simulation_payload=simulation,
        proposal_text=payload.proposal_text,
        trace_id=trace_id,
    )
    await log_audit(
        db,
        user_id=principal.userId,
        action_code="v2.simulation.what_if",
        entity_type="simulation_run",
        entity_id=run_id,
        outcome="success",
        details=simulation.get("summary", {}),
    )
    await db.commit()
    return {
        "run_id": run_id,
        **simulation,
        "explainability": {
            "trace_id": trace_id,
            "rules_applied": [
                {"rule": "drafting_review_merge"},
                {"rule": "impact_engine_projection"},
                {"rule": "review_recommendation_selection"},
            ],
            "model_steps": [],
            "inference_vs_explicit": {"explicit_text_evidence": True, "machine_inference": True},
        },
    }
