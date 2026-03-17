from __future__ import annotations

import re
from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.nebula.retrieval import get_document_sections, list_all_documents


OBLIGATION_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(يجب|يلتزم|يتعين|على\s+\S+\s+أن)\b",
        r"\b(must|shall|required to)\b",
    )
]
DEADLINE_PATTERN = re.compile(r"(خلال\s+\d+\s*(?:يوم|أيام|شهر|أشهر|سنة|سنوات)|within\s+\d+\s*(?:days?|months?|years?))", re.IGNORECASE)
PENALTY_PATTERN = re.compile(r"(يعاقب|غرامة|حبس|عقوبة|penalty|fine|imprisonment)", re.IGNORECASE)
AUTHORITY_PATTERN = re.compile(r"(الوزير|الوزارة|الجهة المختصة|الهيئة|المؤسسة|authority|ministry|regulator)", re.IGNORECASE)
CONDITION_PATTERN = re.compile(r"(إذا|في حال|عند|when|if)", re.IGNORECASE)
EXCEPTION_PATTERN = re.compile(r"(إلا إذا|باستثناء|ما لم|except|unless)", re.IGNORECASE)
DOCUMENT_PATTERN = re.compile(r"(وثيقة|مستند|تقديم|إرفاق|document|form|certificate)", re.IGNORECASE)


def _tokenize_slug_allowlist(raw_value: str) -> set[str]:
    return {token.strip() for token in raw_value.split(",") if token.strip()}


def _topic_keywords(raw_value: str) -> list[str]:
    return [token.strip().lower() for token in raw_value.split(",") if token.strip()]


def _is_commercial_pilot_doc(doc: dict[str, Any]) -> bool:
    allowlist = _tokenize_slug_allowlist(settings.obligation_pilot_doc_slug_allowlist)
    slug = str(doc.get("doc_slug", "")).strip()
    if allowlist and slug in allowlist:
        return True

    doc_type = str(doc.get("doc_type", "")).strip().lower()
    topic = str(doc.get("primary_topic_ar", "")).strip().lower()
    title = str(doc.get("title_ar", "")).strip().lower()
    keywords = _topic_keywords(settings.obligation_pilot_topic_keywords)
    has_keyword = any(keyword in topic or keyword in title for keyword in keywords)
    return doc_type == "law" and has_keyword


def _find_first(pattern: re.Pattern[str], text: str) -> str | None:
    match = pattern.search(text)
    return match.group(1).strip() if match else None


def _extract_obligated_party(text: str) -> str | None:
    marker = re.search(r"(?:يجب|يلتزم|يتعين)\s+([^\n،.]{2,80})", text, re.IGNORECASE)
    if marker:
        return marker.group(1).strip()
    english = re.search(r"(?:must|shall)\s+([^\n,.]{2,80})", text, re.IGNORECASE)
    if english:
        return english.group(1).strip()
    return None


def _extract_action(text: str) -> str:
    sentence = text.strip().split("\n", maxsplit=1)[0]
    sentence = re.sub(r"\s+", " ", sentence).strip()
    return sentence[:400]


def _compute_confidence(*, has_deadline: bool, has_penalty: bool, has_authority: bool, has_party: bool, has_condition: bool, has_exception: bool) -> float:
    score = 0.45
    if has_party:
        score += 0.15
    if has_deadline:
        score += 0.12
    if has_penalty:
        score += 0.12
    if has_authority:
        score += 0.08
    if has_condition:
        score += 0.04
    if has_exception:
        score += 0.04
    return max(0.05, min(0.98, score))


async def extract_obligations_pilot(
    *,
    doc_slug: str | None = None,
    max_documents: int = 25,
) -> dict[str, Any]:
    docs = await list_all_documents()
    if doc_slug:
        docs = [doc for doc in docs if str(doc.get("doc_slug", "")) == doc_slug]
    else:
        docs = [doc for doc in docs if _is_commercial_pilot_doc(doc)]
        docs = docs[: max(1, min(100, int(max_documents)))]

    obligations: list[dict[str, Any]] = []
    for doc in docs:
        target_slug = str(doc.get("doc_slug", ""))
        detail = await get_document_sections(target_slug)
        if detail is None:
            continue
        sector = str(doc.get("primary_topic_ar", "") or doc.get("primary_topic", "") or "commercial")
        for section in detail.get("sections", []):
            raw_text = str(section.get("raw_text", "")).strip()
            if not raw_text:
                continue
            if not any(pattern.search(raw_text) for pattern in OBLIGATION_PATTERNS):
                continue
            deadline = _find_first(DEADLINE_PATTERN, raw_text)
            penalty = _find_first(PENALTY_PATTERN, raw_text)
            authority = _find_first(AUTHORITY_PATTERN, raw_text)
            condition = _find_first(CONDITION_PATTERN, raw_text)
            exception = _find_first(EXCEPTION_PATTERN, raw_text)
            has_required_document = bool(DOCUMENT_PATTERN.search(raw_text))
            obligated_party = _extract_obligated_party(raw_text)
            action = _extract_action(raw_text)
            confidence = _compute_confidence(
                has_deadline=deadline is not None,
                has_penalty=penalty is not None,
                has_authority=authority is not None,
                has_party=obligated_party is not None,
                has_condition=condition is not None,
                has_exception=exception is not None,
            )
            obligations.append(
                {
                    "doc_slug": target_slug,
                    "section_id": str(section.get("section_id", "")),
                    "obligation_text": action,
                    "obligated_party": obligated_party,
                    "deadline_text": deadline,
                    "penalty_text": penalty,
                    "regulator_text": authority,
                    "required_documents": ["document"] if has_required_document else [],
                    "exceptions_text": exception,
                    "conditions_text": condition,
                    "sector": sector,
                    "confidence": round(confidence, 4),
                    "evidence": [
                        {
                            "kind": "section_text",
                            "doc_slug": target_slug,
                            "section_id": str(section.get("section_id", "")),
                            "snippet": raw_text[:500],
                        }
                    ],
                    "status": "published" if confidence >= 0.75 else "review_required",
                }
            )

    return {
        "scope": "commercial_pilot",
        "documents_scanned": len(docs),
        "obligations_found": len(obligations),
        "obligations": obligations,
    }


async def persist_obligations(session: AsyncSession, rows: list[dict[str, Any]]) -> int:
    stmt = text(
        """
        INSERT INTO analysis.obligation_records (
            doc_slug,
            section_id,
            obligation_text,
            obligated_party,
            deadline_text,
            penalty_text,
            regulator_text,
            required_documents,
            exceptions_text,
            conditions_text,
            sector,
            confidence,
            evidence,
            status
        )
        VALUES (
            :doc_slug,
            :section_id,
            :obligation_text,
            :obligated_party,
            :deadline_text,
            :penalty_text,
            :regulator_text,
            :required_documents,
            :exceptions_text,
            :conditions_text,
            :sector,
            :confidence,
            :evidence,
            :status
        )
        ON CONFLICT (doc_slug, section_id, obligation_text)
        DO UPDATE SET
            obligated_party = EXCLUDED.obligated_party,
            deadline_text = EXCLUDED.deadline_text,
            penalty_text = EXCLUDED.penalty_text,
            regulator_text = EXCLUDED.regulator_text,
            required_documents = EXCLUDED.required_documents,
            exceptions_text = EXCLUDED.exceptions_text,
            conditions_text = EXCLUDED.conditions_text,
            sector = EXCLUDED.sector,
            confidence = EXCLUDED.confidence,
            evidence = EXCLUDED.evidence,
            status = EXCLUDED.status,
            updated_at = NOW()
        """
    ).bindparams(
        bindparam("required_documents", type_=JSONB),
        bindparam("evidence", type_=JSONB),
    )
    count = 0
    for row in rows:
        await session.execute(
            stmt,
            {
                "doc_slug": row.get("doc_slug"),
                "section_id": row.get("section_id"),
                "obligation_text": row.get("obligation_text"),
                "obligated_party": row.get("obligated_party"),
                "deadline_text": row.get("deadline_text"),
                "penalty_text": row.get("penalty_text"),
                "regulator_text": row.get("regulator_text"),
                "required_documents": row.get("required_documents", []),
                "exceptions_text": row.get("exceptions_text"),
                "conditions_text": row.get("conditions_text"),
                "sector": row.get("sector"),
                "confidence": float(row.get("confidence", 0.0)),
                "evidence": row.get("evidence", []),
                "status": row.get("status", "review_required"),
            },
        )
        count += 1
    return count


async def list_obligations(
    session: AsyncSession,
    *,
    doc_slug: str | None = None,
    sector: str | None = None,
    status: str | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    clauses = []
    params: dict[str, Any] = {"limit": max(1, min(1000, int(limit)))}
    if doc_slug:
        clauses.append("doc_slug = :doc_slug")
        params["doc_slug"] = doc_slug
    if sector:
        clauses.append("sector = :sector")
        params["sector"] = sector
    if status:
        clauses.append("status = :status")
        params["status"] = status
    where_clause = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    result = await session.execute(
        text(
            f"""
            SELECT
                obligation_id::text AS obligation_id,
                doc_slug,
                section_id,
                obligation_text,
                obligated_party,
                deadline_text,
                penalty_text,
                regulator_text,
                required_documents,
                exceptions_text,
                conditions_text,
                sector,
                confidence,
                evidence,
                status,
                created_at,
                updated_at
            FROM analysis.obligation_records
            {where_clause}
            ORDER BY confidence DESC, updated_at DESC
            LIMIT :limit
            """
        ),
        params,
    )
    rows = result.mappings().all()
    return [
        {
            "obligation_id": str(row["obligation_id"]),
            "doc_slug": str(row["doc_slug"]),
            "section_id": str(row["section_id"]),
            "obligation_text": str(row["obligation_text"]),
            "obligated_party": row["obligated_party"],
            "deadline_text": row["deadline_text"],
            "penalty_text": row["penalty_text"],
            "regulator_text": row["regulator_text"],
            "required_documents": list(row["required_documents"] or []),
            "exceptions_text": row["exceptions_text"],
            "conditions_text": row["conditions_text"],
            "sector": row["sector"],
            "confidence": float(row["confidence"]),
            "evidence": list(row["evidence"] or []),
            "status": str(row["status"]),
            "created_at": row["created_at"].isoformat() if row["created_at"] else None,
            "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
        }
        for row in rows
    ]


async def review_obligation(
    session: AsyncSession,
    *,
    obligation_id: str,
    reviewer_user_id: str | None,
    decision: str,
    notes: str | None = None,
    overrides: dict[str, Any] | None = None,
) -> bool:
    update_result = await session.execute(
        text(
            """
            UPDATE analysis.obligation_records
            SET
                status = :status,
                updated_at = NOW()
            WHERE obligation_id = :obligation_id
            RETURNING obligation_id::text
            """
        ),
        {
            "obligation_id": obligation_id,
            "status": "published" if decision == "approve" else ("overridden" if decision == "override" else "review_required"),
        },
    )
    updated = update_result.scalar_one_or_none()
    if updated is None:
        return False

    await session.execute(
        text(
            """
            INSERT INTO analysis.obligation_reviews (
                obligation_id,
                reviewer_user_id,
                decision,
                notes,
                overrides
            )
            VALUES (
                :obligation_id,
                :reviewer_user_id,
                :decision,
                :notes,
                :overrides
            )
            """
        ).bindparams(bindparam("overrides", type_=JSONB)),
        {
            "obligation_id": obligation_id,
            "reviewer_user_id": reviewer_user_id,
            "decision": decision,
            "notes": notes,
            "overrides": overrides or {},
        },
    )
    return True

