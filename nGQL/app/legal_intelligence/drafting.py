from __future__ import annotations

import re
from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from app.nebula.retrieval import query_hybrid_context


AMBIGUITY_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(مناسب|حسب الحاجة|عند الاقتضاء|بشكلٍ ما)\b",
        r"\b(as appropriate|as needed|reasonable)\b",
    )
]
MISSING_REFERENCE_PATTERN = re.compile(r"(وفق|استناد[اًا]|بموجب|according to|pursuant to)", re.IGNORECASE)
EXPLICIT_REFERENCE_PATTERN = re.compile(r"(قانون|نظام|مادة|رقم\s+\d+|article\s+\d+)", re.IGNORECASE)


def _contains_duplicate_sentence(text: str) -> bool:
    lines = [line.strip() for line in re.split(r"[.\n]+", text) if line.strip()]
    seen: set[str] = set()
    for line in lines:
        key = re.sub(r"\s+", " ", line.lower())
        if key in seen:
            return True
        seen.add(key)
    return False


def _terminology_findings(text: str) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    pairs = [
        ("الجهة المختصة", "السلطة المختصة"),
        ("الترخيص", "الإجازة"),
        ("العقد", "الاتفاقية"),
    ]
    normalized = text.lower()
    for left, right in pairs:
        if left in normalized and right in normalized:
            findings.append(
                {
                    "type": "terminology_inconsistency",
                    "severity": "major",
                    "message": f"Potential term inconsistency between '{left}' and '{right}'.",
                }
            )
    return findings


def _quality_score(findings_count: int, critical_count: int) -> int:
    score = 100 - (findings_count * 7) - (critical_count * 12)
    return max(0, min(100, score))


async def run_drafting_review(
    *,
    draft_text: str,
    title: str | None = None,
    context_doc_slug: str | None = None,
) -> dict[str, Any]:
    if not draft_text.strip():
        raise ValueError("draft_text is required.")

    retrieval_hits = await query_hybrid_context(query_text=draft_text, query_embedding=None, top_k=8)
    conflict_findings: list[dict[str, Any]] = []
    overlap_findings: list[dict[str, Any]] = []
    structural_findings: list[dict[str, Any]] = []
    missing_reference_findings: list[dict[str, Any]] = []
    terminology_findings = _terminology_findings(draft_text)

    for item in retrieval_hits:
        source = str(item.get("source", ""))
        doc_slug = str(item.get("doc_slug", ""))
        snippet = str(item.get("raw_text", "") or item.get("normalized_text", ""))
        if source in {"passage_keyword", "passage_semantic"} and snippet:
            overlap_findings.append(
                {
                    "type": "potential_overlap",
                    "severity": "minor",
                    "doc_slug": doc_slug,
                    "message": "Draft text overlaps with existing legal passage.",
                    "evidence": snippet[:280],
                }
            )
        if "repeal" in snippet.lower() or "تعارض" in snippet:
            conflict_findings.append(
                {
                    "type": "potential_conflict",
                    "severity": "major",
                    "doc_slug": doc_slug,
                    "message": "Retrieved context includes conflict/repeal signals.",
                }
            )

    if _contains_duplicate_sentence(draft_text):
        structural_findings.append(
            {
                "type": "duplicate_clause",
                "severity": "minor",
                "message": "Draft appears to contain repeated clause text.",
            }
        )
    if any(pattern.search(draft_text) for pattern in AMBIGUITY_PATTERNS):
        structural_findings.append(
            {
                "type": "ambiguity",
                "severity": "major",
                "message": "Draft includes ambiguous terms that may reduce enforceability.",
            }
        )
    if MISSING_REFERENCE_PATTERN.search(draft_text) and not EXPLICIT_REFERENCE_PATTERN.search(draft_text):
        missing_reference_findings.append(
            {
                "type": "missing_reference",
                "severity": "major",
                "message": "Draft references legal basis language without explicit law/article citation.",
            }
        )

    findings_count = (
        len(conflict_findings)
        + len(overlap_findings)
        + len(terminology_findings)
        + len(structural_findings)
        + len(missing_reference_findings)
    )
    critical_count = sum(
        1
        for bucket in (
            conflict_findings,
            overlap_findings,
            terminology_findings,
            structural_findings,
            missing_reference_findings,
        )
        for item in bucket
        if str(item.get("severity", "")) == "critical"
    )

    affected_doc_slugs = sorted({str(item.get("doc_slug", "")) for item in retrieval_hits if str(item.get("doc_slug", "")).strip()})
    suggested_entities = [
        "Legislative drafting committee",
        "Regulatory authority",
        "Legal policy unit",
    ]
    if context_doc_slug:
        suggested_entities.append(f"Maintainers of {context_doc_slug}")

    return {
        "input": {
            "title": title,
            "context_doc_slug": context_doc_slug,
            "draft_length": len(draft_text),
        },
        "quality_score": _quality_score(findings_count, critical_count),
        "conflict_findings": conflict_findings,
        "overlap_findings": overlap_findings,
        "terminology_findings": terminology_findings,
        "structural_findings": structural_findings,
        "missing_reference_findings": missing_reference_findings,
        "affected_laws": affected_doc_slugs[:12],
        "suggested_follow_up_review_entities": suggested_entities,
        "evidence": retrieval_hits,
        "confidence": {
            "overall": max(0.2, min(0.95, 0.85 - (findings_count * 0.03))),
            "components": {
                "retrieval_coverage": min(1.0, len(retrieval_hits) / 8.0),
                "deterministic_checks": 0.9,
            },
        },
    }


async def persist_draft_review(
    session: AsyncSession,
    *,
    run_payload: dict[str, Any],
    trace_id: str | None = None,
) -> str:
    run_stmt = text(
        """
        INSERT INTO analysis.draft_review_runs (
            trace_id,
            source_doc_slug,
            draft_text,
            quality_score,
            summary
        )
        VALUES (
            :trace_id,
            :source_doc_slug,
            :draft_text,
            :quality_score,
            :summary
        )
        RETURNING run_id::text
        """
    ).bindparams(bindparam("summary", type_=JSONB))
    run_result = await session.execute(
        run_stmt,
        {
            "trace_id": trace_id,
            "source_doc_slug": run_payload.get("input", {}).get("context_doc_slug"),
            "draft_text": run_payload.get("draft_text", ""),
            "quality_score": int(run_payload.get("quality_score", 0)),
            "summary": {
                "affected_laws": run_payload.get("affected_laws", []),
                "confidence": run_payload.get("confidence", {}),
            },
        },
    )
    run_id = str(run_result.scalar_one())

    finding_stmt = text(
        """
        INSERT INTO analysis.draft_review_findings (
            run_id,
            finding_category,
            severity,
            finding_text,
            cited_refs,
            recommendation
        )
        VALUES (
            :run_id,
            :finding_category,
            :severity,
            :finding_text,
            :cited_refs,
            :recommendation
        )
        """
    ).bindparams(bindparam("cited_refs", type_=JSONB))
    buckets = [
        ("conflict", run_payload.get("conflict_findings", [])),
        ("overlap", run_payload.get("overlap_findings", [])),
        ("terminology", run_payload.get("terminology_findings", [])),
        ("structural", run_payload.get("structural_findings", [])),
        ("missing_reference", run_payload.get("missing_reference_findings", [])),
    ]
    for category, rows in buckets:
        for row in rows:
            await session.execute(
                finding_stmt,
                {
                    "run_id": run_id,
                    "finding_category": category,
                    "severity": row.get("severity", "minor"),
                    "finding_text": row.get("message", ""),
                    "cited_refs": [{"doc_slug": row.get("doc_slug")}]
                    if row.get("doc_slug")
                    else [],
                    "recommendation": "Review and align draft terminology and references.",
                },
            )
    return run_id

