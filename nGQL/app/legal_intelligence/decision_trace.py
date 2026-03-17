from __future__ import annotations

from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession


async def record_decision_trace(
    session: AsyncSession,
    *,
    engine: str,
    run_ref: str | None,
    input_snapshot: dict[str, Any] | None = None,
    rules_applied: list[dict[str, Any]] | None = None,
    model_calls: list[dict[str, Any]] | None = None,
    evidence_refs: list[dict[str, Any]] | None = None,
    final_decision: dict[str, Any] | None = None,
    confidence_breakdown: dict[str, Any] | None = None,
    human_review_required: bool = False,
) -> str:
    stmt = text(
        """
        INSERT INTO analysis.decision_traces (
            engine,
            run_ref,
            input_snapshot,
            rules_applied,
            model_calls,
            evidence_refs,
            final_decision,
            confidence_breakdown,
            human_review_required
        )
        VALUES (
            :engine,
            :run_ref,
            :input_snapshot,
            :rules_applied,
            :model_calls,
            :evidence_refs,
            :final_decision,
            :confidence_breakdown,
            :human_review_required
        )
        RETURNING trace_id::text
        """
    ).bindparams(
        bindparam("input_snapshot", type_=JSONB),
        bindparam("rules_applied", type_=JSONB),
        bindparam("model_calls", type_=JSONB),
        bindparam("evidence_refs", type_=JSONB),
        bindparam("final_decision", type_=JSONB),
        bindparam("confidence_breakdown", type_=JSONB),
    )
    result = await session.execute(
        stmt,
        {
            "engine": engine,
            "run_ref": run_ref,
            "input_snapshot": input_snapshot or {},
            "rules_applied": rules_applied or [],
            "model_calls": model_calls or [],
            "evidence_refs": evidence_refs or [],
            "final_decision": final_decision or {},
            "confidence_breakdown": confidence_breakdown or {},
            "human_review_required": bool(human_review_required),
        },
    )
    return str(result.scalar_one())

