from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_permissions
from app.auth.schemas import Principal
from app.db.postgres import get_db_session
from app.db.repository import log_audit
from app.legal_intelligence.legislation_search import search_legislation_documents
from app.legal_intelligence.decision_trace import record_decision_trace
from app.legal_intelligence.time_machine import build_law_timeline, build_version_diff, resolve_as_of_version
from app.nebula.retrieval import list_all_documents

router = APIRouter(prefix="/api/v2/time-machine", tags=["v2-time-machine"])


def _dedupe_documents_by_slug(docs: list[dict]) -> list[dict]:
    by_slug: dict[str, dict] = {}
    for doc in docs:
        slug = str(doc.get("doc_slug", "")).strip()
        if not slug:
            continue
        if slug not in by_slug:
            by_slug[slug] = doc
            continue
        existing = by_slug[slug]
        existing_quality = sum(
            1
            for field in ("title_ar", "title_en", "doc_id", "publication_date", "effective_date")
            if str(existing.get(field, "")).strip()
        )
        current_quality = sum(
            1
            for field in ("title_ar", "title_en", "doc_id", "publication_date", "effective_date")
            if str(doc.get(field, "")).strip()
        )
        if current_quality > existing_quality:
            by_slug[slug] = doc
    return list(by_slug.values())


async def _resolve_doc_slug(value: str) -> str:
    normalized = str(value).strip()
    if not normalized:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="doc_slug is required.")
    docs = _dedupe_documents_by_slug(await list_all_documents())
    matches = search_legislation_documents(docs=docs, query=normalized, limit=1)
    if not matches:
        # Keep backward compatibility: allow explicit slug values even when metadata
        # isn't currently indexed in the local list response.
        return normalized
    return matches[0].doc_slug


@router.get("/laws/{doc_slug}")
async def get_law_timeline(
    doc_slug: str,
    principal: Principal = Depends(require_permissions("timeline.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    resolved_doc_slug = await _resolve_doc_slug(doc_slug)
    try:
        timeline = build_law_timeline(resolved_doc_slug)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    trace_id = await record_decision_trace(
        db,
        engine="time_machine",
        run_ref=None,
        input_snapshot={"query": doc_slug, "resolved_doc_slug": resolved_doc_slug},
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
        entity_id=resolved_doc_slug,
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


@router.get("/search")
async def search_time_machine_laws(
    q: str = Query(..., min_length=1),
    limit: int = Query(default=20, ge=1, le=100),
    _: Principal = Depends(require_permissions("timeline.read")),
) -> dict:
    docs = _dedupe_documents_by_slug(await list_all_documents())
    matches = search_legislation_documents(docs=docs, query=q, limit=limit)
    return {
        "query": q,
        "matches": [
            {
                "doc_slug": row.doc_slug,
                "doc_id": row.doc_id,
                "title_ar": row.title_ar,
                "title_en": row.title_en,
                "score": row.score,
                "match_type": row.match_type,
            }
            for row in matches
        ],
    }


@router.get("/as-of")
async def get_as_of_state(
    doc_slug: str = Query(..., min_length=1),
    as_of_date: str | None = Query(default=None, min_length=10),
    principal: Principal = Depends(require_permissions("timeline.read")),
    db: AsyncSession = Depends(get_db_session),
    date_legacy: str | None = Query(default=None, alias="date", min_length=10),
) -> dict:
    resolved_doc_slug = await _resolve_doc_slug(doc_slug)
    effective_as_of_date = as_of_date or date_legacy
    if not effective_as_of_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="as_of_date is required.")

    try:
        payload = resolve_as_of_version(resolved_doc_slug, effective_as_of_date)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    await log_audit(
        db,
        user_id=principal.userId,
        action_code="v2.time_machine.as_of.read",
        entity_type="law",
        entity_id=resolved_doc_slug,
        outcome="success",
        details={"as_of_date": effective_as_of_date},
    )
    await db.commit()
    return payload


@router.get("/diff")
async def get_version_diff(
    doc_slug: str = Query(..., min_length=1),
    from_version: str | None = Query(default=None, min_length=1),
    to_version: str | None = Query(default=None, min_length=1),
    from_date: str | None = Query(default=None, min_length=1),
    to_date: str | None = Query(default=None, min_length=1),
    context_lines: int = Query(default=2, ge=0, le=10),
    principal: Principal = Depends(require_permissions("timeline.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    resolved_doc_slug = await _resolve_doc_slug(doc_slug)
    from_value = from_version or from_date
    to_value = to_version or to_date
    if not from_value or not to_value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="from_version and to_version are required.",
        )

    try:
        payload = await build_version_diff(
            doc_slug=resolved_doc_slug,
            from_version_id=from_value,
            to_version_id=to_value,
            context_lines=context_lines,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    await log_audit(
        db,
        user_id=principal.userId,
        action_code="v2.time_machine.diff.read",
        entity_type="law",
        entity_id=resolved_doc_slug,
        outcome="success",
        details={"from_version": from_value, "to_version": to_value},
    )
    await db.commit()
    return payload
