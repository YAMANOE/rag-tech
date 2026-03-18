from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.guardrails import clamp_conflict_count
from app.core.config import settings
from app.db.postgres import get_db_session
from app.db.repository import has_permission
from app.nebula.retrieval import (
    get_document_sections,
    list_all_documents,
    query_hybrid_context,
    query_passages_by_doc_slug,
    query_document_conflicts,
    query_document_relations,
    query_document_versions,
)
from app.legal_intelligence.legislation_search import search_legislation_documents

router = APIRouter(prefix="/api/v1", tags=["legislation"])


class SectionOut(BaseModel):
    section_id: str
    section_label: str
    raw_text: str
    normalized_text: str
    section_type: str
    section_number: str
    parent_section_id: str
    display_order: str
    version_id: str


class DocumentDetailOut(BaseModel):
    doc_slug: str
    doc_id: str
    title_ar: str
    title_en: str
    doc_type: str = ""
    doc_type_key: str = "other"
    doc_type_label: str = "Other"
    doc_number: str = ""
    issue_year: str = ""
    number_applicable: bool = True
    official_reference: str = ""
    number_source: str = ""
    publication_date: str = ""
    effective_date: str = ""
    status_normalized: str = ""
    primary_topic_ar: str = ""
    sections: list[SectionOut]


class DocumentListItem(BaseModel):
    doc_slug: str
    doc_id: str
    title_ar: str
    title_en: str


class RegulationListItem(BaseModel):
    id: str
    docSlug: str
    titleAr: str
    titleEn: str
    status: str
    category: str
    docTypeKey: str = "other"
    docTypeLabel: str = "Other"
    docNumber: str = ""
    issueYear: str = ""
    numberApplicable: bool = True
    officialReference: str = ""
    numberSource: str = ""
    publishedAt: str
    conflictCount: int


class DocumentRelationOut(BaseModel):
    source_doc_slug: str
    target_doc_slug: str
    edge_type: str
    source_title_ar: str
    target_title_ar: str


class DocumentVersionOut(BaseModel):
    doc_slug: str
    version_id: str
    version_label: str
    issue_date: str
    section_id: str
    section_label: str


class LegislationSearchItem(BaseModel):
    doc_slug: str
    doc_id: str
    title_ar: str
    title_en: str
    score: int
    match_type: str


class SectionSearchItem(BaseModel):
    doc_slug: str
    title_ar: str
    title_en: str
    section_id: str
    section_label: str
    section_type: str
    snippet: str
    score: float
    verification: str = "verified"


def _build_searchable_text(doc_slug: str, title_ar: str, title_en: str) -> str:
    return f"{doc_slug} {title_ar} {title_en}".lower()


def _doc_quality_score(doc: dict[str, Any]) -> int:
    score_fields = (
        "title_ar",
        "title_en",
        "doc_id",
        "doc_number",
        "issue_year",
        "publication_date",
        "effective_date",
        "status_normalized",
        "primary_topic_ar",
    )
    return sum(1 for field in score_fields if str(doc.get(field, "")).strip())


def _dedupe_documents_by_slug(docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_slug: dict[str, dict[str, Any]] = {}
    for doc in docs:
        doc_slug = str(doc.get("doc_slug", "")).strip()
        if not doc_slug:
            continue
        existing = by_slug.get(doc_slug)
        if existing is None or _doc_quality_score(doc) > _doc_quality_score(existing):
            by_slug[doc_slug] = doc
    return list(by_slug.values())


def _doc_access_flags(doc_slug: str, title_ar: str, title_en: str) -> tuple[bool, bool]:
    searchable = _build_searchable_text(doc_slug, title_ar, title_en)
    is_draft = any(keyword in searchable for keyword in settings.draft_keywords)
    is_sensitive = any(keyword in searchable for keyword in settings.sensitive_keywords)
    return is_draft, is_sensitive


_MISSING_TOKENS = {
    "",
    "0",
    "00",
    "000",
    "unknown",
    "null",
    "none",
    "n/a",
    "na",
    "-",
    "—",
    "غير معروف",
    "غير متوفر",
}


def _clean_str(value: Any) -> str:
    return str(value or "").strip()


def _normalize_legislation_number(value: Any) -> str:
    token = _clean_str(value)
    if token.lower() in _MISSING_TOKENS:
        return ""
    if token.isdigit() and int(token) == 0:
        return ""
    return token


def _normalize_issue_year(value: Any) -> str:
    token = _clean_str(value)
    if token.lower() in _MISSING_TOKENS:
        return ""
    if token.isdigit() and int(token) == 0:
        return ""
    if token.isdigit() and len(token) != 4:
        return ""
    return token


def _normalize_english_title(value: Any) -> str:
    token = _clean_str(value)
    if not token:
        return ""
    has_latin = bool(re.search(r"[A-Za-z]", token))
    has_arabic = bool(re.search(r"[\u0600-\u06FF]", token))
    if has_arabic and not has_latin:
        return ""
    return token


def _normalize_doc_type(doc_type: Any, title_ar: str = "", primary_topic: str = "") -> tuple[str, str]:
    token = f"{_clean_str(doc_type)} {_clean_str(primary_topic)} {_clean_str(title_ar)}".lower()
    if "law" in token or "قانون" in token:
        return "law", "Law"
    if "regulation" in token or "نظام" in token:
        return "regulation", "Regulation"
    if "instruction" in token or "تعليم" in token:
        return "instructions", "Instructions"
    if "agreement" in token or "اتفاق" in token:
        return "agreement", "Agreement"
    return "other", "Other"


def _sanitize_arabic_title(title_ar: str, doc_number: str) -> str:
    cleaned = _clean_str(title_ar)
    if not cleaned:
        return ""
    if re.search(r"رقم\s*0+\s*لسنة\s*\d{4}", cleaned):
        if doc_number:
            return re.sub(r"رقم\s*0+\s*لسنة", f"رقم {doc_number} لسنة", cleaned)
        cleaned = re.sub(r"\s*رقم\s*0+\s*لسنة\s*\d{4}", "", cleaned).strip()
        cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned


def _extract_number_year_from_slug(doc_slug: str) -> tuple[str, str]:
    slug = _clean_str(doc_slug).lower()
    match = re.match(r"^(law|regulation|instructions?|instruction|agreement)-(\d{4})-(\d{1,4})$", slug)
    if not match:
        return "", ""
    year = match.group(2)
    number = match.group(3)
    if number.isdigit() and int(number) == 0:
        return "", year
    return number, year


def _extract_number_year_from_title(title_ar: str) -> tuple[str, str]:
    text = _clean_str(title_ar)
    if not text:
        return "", ""
    match = re.search(r"رقم\s*([0-9]{1,4})\s*لسنة\s*([0-9]{4})", text)
    if not match:
        return "", ""
    number = match.group(1)
    year = match.group(2)
    if number.isdigit() and int(number) == 0:
        return "", year
    return number, year


def _resolve_number_year(doc: dict[str, Any], *, doc_type_key: str, title_ar: str) -> tuple[str, str, str]:
    number = _normalize_legislation_number(doc.get("doc_number", ""))
    year = _normalize_issue_year(doc.get("issue_year", ""))
    source = "structured"

    if number and year and number.isdigit() and len(number) == 4 and year.isdigit() and len(year) <= 3:
        number, year = year, number
        source = "structured_swapped_fix"

    slug_number, slug_year = _extract_number_year_from_slug(_clean_str(doc.get("doc_slug", "")))
    if not number and slug_number:
        number = slug_number
        source = "slug"
    if not year and slug_year:
        year = slug_year
        source = "slug"

    title_number, title_year = _extract_number_year_from_title(title_ar)
    if not number and title_number:
        number = title_number
        source = "title_regex"
    if not year and title_year:
        year = title_year
        source = "title_regex"

    if doc_type_key in {"agreement", "other"} and not number:
        source = "not_applicable"

    return number, year, source


def _build_reference_fields(doc: dict[str, Any], title_ar: str, doc_type_key: str) -> tuple[str, str, bool, str, str]:
    number, year, source = _resolve_number_year(doc, doc_type_key=doc_type_key, title_ar=title_ar)
    number_applicable = doc_type_key in {"law", "regulation", "instructions"}
    if number_applicable:
        return number, year, True, "", source

    # For agreements/other, a law-style legislation number may not apply.
    if number and year:
        return "", "", False, f"{number}/{year}", source
    if number:
        return "", "", False, number, source
    return "", "", False, "", source


def _is_doc_allowed(is_draft: bool, is_sensitive: bool, can_read_draft: bool, can_read_sensitive: bool) -> bool:
    if is_draft and not can_read_draft:
        return False
    if is_sensitive and not can_read_sensitive:
        return False
    return True


@router.get("/legislation", response_model=list[DocumentListItem])
async def list_legislation(
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    """List all legislation documents from NebulaGraph."""
    try:
        docs = _dedupe_documents_by_slug(await list_all_documents())
        user_id = str(getattr(request.state, "auth_user_id", "")).strip()

        can_read_draft = (
            await has_permission(db, user_id, "legislation.draft.read", "regulation.read")
            if user_id
            else False
        )
        can_read_sensitive = (
            await has_permission(db, user_id, "legislation.sensitive.read", "regulation.read")
            if user_id
            else False
        )

        filtered: list[dict[str, Any]] = []
        for d in docs:
            doc_slug = str(d.get("doc_slug", ""))
            title_ar = str(d.get("title_ar", ""))
            title_en = str(d.get("title_en", ""))
            if not title_ar.strip() and not title_en.strip():
                continue
            is_draft, is_sensitive = _doc_access_flags(doc_slug, title_ar, title_en)

            if not _is_doc_allowed(is_draft, is_sensitive, can_read_draft, can_read_sensitive):
                continue

            filtered.append(
                {
                    "doc_slug": doc_slug,
                    "doc_id": str(d.get("doc_id", "")),
                    "title_ar": title_ar,
                    "title_en": title_en,
                }
            )

        return [
            {
                "doc_slug": str(d.get("doc_slug", "")),
                "doc_id": str(d.get("doc_id", "")),
                "title_ar": str(d.get("title_ar", "")),
                "title_en": str(d.get("title_en", "")),
            }
            for d in filtered
            if d.get("doc_slug")
        ]
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to fetch legislation list: {exc}",
        ) from exc


@router.get("/legislation/search", response_model=list[LegislationSearchItem])
async def search_legislation(
    request: Request,
    q: str = Query(..., min_length=1),
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    try:
        docs = _dedupe_documents_by_slug(await list_all_documents())
        user_id = str(getattr(request.state, "auth_user_id", "")).strip()

        can_read_draft = (
            await has_permission(db, user_id, "legislation.draft.read", "regulation.read")
            if user_id
            else False
        )
        can_read_sensitive = (
            await has_permission(db, user_id, "legislation.sensitive.read", "regulation.read")
            if user_id
            else False
        )

        allowed_docs: list[dict[str, Any]] = []
        for doc in docs:
            doc_slug = str(doc.get("doc_slug", ""))
            title_ar = str(doc.get("title_ar", ""))
            title_en = str(doc.get("title_en", ""))
            is_draft, is_sensitive = _doc_access_flags(doc_slug, title_ar, title_en)
            if _is_doc_allowed(is_draft, is_sensitive, can_read_draft, can_read_sensitive):
                allowed_docs.append(doc)

        matches = search_legislation_documents(docs=allowed_docs, query=q, limit=limit)
        return [
            {
                "doc_slug": row.doc_slug,
                "doc_id": row.doc_id,
                "title_ar": row.title_ar,
                "title_en": row.title_en,
                "score": row.score,
                "match_type": row.match_type,
            }
            for row in matches
        ]
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to search legislation: {exc}",
        ) from exc


@router.get("/legislation/sections/search", response_model=list[SectionSearchItem])
async def search_legislation_sections(
    request: Request,
    q: str = Query(..., min_length=2),
    doc_slug: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    try:
        user_id = str(getattr(request.state, "auth_user_id", "")).strip()
        if not user_id or not await has_permission(db, user_id, "regulation.read"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Legislation access denied")

        if doc_slug:
            raw_rows = await query_passages_by_doc_slug(doc_slug, q, top_k=limit)
        else:
            raw_rows = await query_hybrid_context(query_text=q, query_embedding=None, top_k=limit * 2)

        rows: list[dict[str, Any]] = []
        seen: set[tuple[str, str, str]] = set()
        for row in raw_rows:
            section_id = str(row.get("section_id", "")).strip()
            source = str(row.get("source", "")).strip()
            if not section_id or source.startswith("metadata"):
                continue
            slug = str(row.get("doc_slug", "")).strip()
            section_label = str(row.get("section_label", "")).strip()
            key = (slug, section_id, section_label)
            if key in seen:
                continue
            seen.add(key)
            text_value = str(row.get("raw_text", "") or row.get("normalized_text", "")).strip()
            snippet = text_value[:420]
            rows.append(
                {
                    "doc_slug": slug,
                    "title_ar": str(row.get("title_ar", "")).strip(),
                    "title_en": str(row.get("title_en", "")).strip(),
                    "section_id": section_id,
                    "section_label": section_label,
                    "section_type": str(row.get("section_type", "")).strip(),
                    "snippet": snippet,
                    "score": float(row.get("score", 0.0)),
                    "verification": "verified",
                }
            )

        rows.sort(key=lambda item: float(item.get("score", 0.0)), reverse=True)
        return rows[:limit]
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to search legislation sections: {exc}",
        ) from exc


@router.get("/regulations")
async def list_regulations(
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        docs = _dedupe_documents_by_slug(await list_all_documents())
        conflict_counts_result = await db.execute(
            text(
                """
                SELECT doc_slug, COUNT(*)::int AS total
                FROM (
                  SELECT source_doc_slug AS doc_slug FROM analysis.conflicts WHERE status IN ('open', 'reviewed')
                  UNION ALL
                  SELECT target_doc_slug AS doc_slug FROM analysis.conflicts WHERE status IN ('open', 'reviewed') AND target_doc_slug IS NOT NULL
                ) items
                GROUP BY doc_slug
                """
            )
        )
        conflict_counts = {
            str(row.doc_slug): int(row.total)
            for row in conflict_counts_result.mappings().all()
            if row.doc_slug
        }
        items = []
        for doc in docs:
            raw_title_ar = _clean_str(doc.get("title_ar", ""))
            title_en = _normalize_english_title(doc.get("title_en", ""))
            title_ar = _sanitize_arabic_title(raw_title_ar, _normalize_legislation_number(doc.get("doc_number", "")))
            if not title_ar.strip() and not title_en.strip():
                continue
            status_value = str(doc.get("status_normalized", "") or "active").lower()
            if "repeal" in status_value:
                ui_status = "repealed"
            elif "supersed" in status_value or "amend" in status_value:
                ui_status = "superseded"
            elif "draft" in status_value:
                ui_status = "draft"
            else:
                ui_status = "active"

            doc_type_key, doc_type_label = _normalize_doc_type(
                doc.get("doc_type", ""),
                title_ar,
                doc.get("primary_topic_ar", ""),
            )
            doc_number, issue_year, number_applicable, official_reference, number_source = _build_reference_fields(
                doc,
                title_ar,
                doc_type_key,
            )
            items.append(
                {
                    "id": str(doc.get("doc_slug", "")),
                    "docSlug": str(doc.get("doc_slug", "")),
                    "titleAr": title_ar,
                    "titleEn": title_en,
                    "status": ui_status,
                    "category": str(doc.get("primary_topic_ar", "") or doc.get("doc_type", "") or "General"),
                    "docTypeKey": doc_type_key,
                    "docTypeLabel": doc_type_label,
                    "docNumber": doc_number,
                    "issueYear": issue_year,
                    "numberApplicable": number_applicable,
                    "officialReference": official_reference,
                    "numberSource": number_source,
                    "publishedAt": str(doc.get("publication_date", "") or ""),
                    "conflictCount": clamp_conflict_count(
                        int(conflict_counts.get(str(doc.get("doc_slug", "")), 0))
                    ),
                }
            )
        items.sort(key=lambda item: str(item["publishedAt"]), reverse=True)
        return {"items": items, "total": len(items)}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to fetch regulations list: {exc}",
        ) from exc


@router.get("/legislation/{doc_slug}", response_model=DocumentDetailOut)
async def get_legislation_detail(
    doc_slug: str,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Fetch a specific legislation document with its sections from NebulaGraph."""
    try:
        doc = await get_document_sections(doc_slug)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{doc_slug}' not found in the database.",
            )
        user_id = str(getattr(request.state, "auth_user_id", "")).strip()
        title_ar = str(doc.get("title_ar", ""))
        title_en = str(doc.get("title_en", ""))
        is_draft, is_sensitive = _doc_access_flags(doc_slug, title_ar, title_en)

        if is_draft and not await has_permission(db, user_id, "legislation.draft.read", "regulation.read"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Draft legislation access denied")
        if is_sensitive and not await has_permission(db, user_id, "legislation.sensitive.read", "regulation.read"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Sensitive legislation access denied")

        normalized_title_ar = _sanitize_arabic_title(title_ar, _normalize_legislation_number(doc.get("doc_number", "")))
        doc_type_key, doc_type_label = _normalize_doc_type(
            doc.get("doc_type", ""),
            normalized_title_ar,
            doc.get("primary_topic_ar", ""),
        )
        doc_number, issue_year, number_applicable, official_reference, number_source = _build_reference_fields(
            doc,
            normalized_title_ar,
            doc_type_key,
        )

        return {
            "doc_slug": str(doc.get("doc_slug", doc_slug)),
            "doc_id": str(doc.get("doc_id", "")),
            "title_ar": normalized_title_ar,
            "title_en": _normalize_english_title(doc.get("title_en", "")),
            "doc_type": str(doc.get("doc_type", "")),
            "doc_type_key": doc_type_key,
            "doc_type_label": doc_type_label,
            "doc_number": doc_number,
            "issue_year": issue_year,
            "number_applicable": number_applicable,
            "official_reference": official_reference,
            "number_source": number_source,
            "publication_date": str(doc.get("publication_date", "")),
            "effective_date": str(doc.get("effective_date", "")),
            "status_normalized": str(doc.get("status_normalized", "")),
            "primary_topic_ar": str(doc.get("primary_topic_ar", "")),
            "sections": [
                {
                    "section_id": str(s.get("section_id", "")),
                    "section_label": str(s.get("section_label", "")),
                    "raw_text": str(s.get("raw_text", "")),
                    "normalized_text": str(s.get("normalized_text", "")),
                    "section_type": str(s.get("section_type", "")),
                    "section_number": str(s.get("section_number", "")),
                    "parent_section_id": str(s.get("parent_section_id", "")),
                    "display_order": str(s.get("display_order", "")),
                    "version_id": str(s.get("version_id", "")),
                }
                for s in doc.get("sections", [])
            ],
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch document detail: {exc}",
        ) from exc


@router.get("/legislation/{doc_slug}/relations", response_model=list[DocumentRelationOut])
async def get_legislation_relations(
    doc_slug: str,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    try:
        doc = await get_document_sections(doc_slug)
        if doc is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

        user_id = str(getattr(request.state, "auth_user_id", "")).strip()
        title_ar = str(doc.get("title_ar", ""))
        title_en = str(doc.get("title_en", ""))
        is_draft, is_sensitive = _doc_access_flags(doc_slug, title_ar, title_en)

        if is_draft and not await has_permission(db, user_id, "legislation.draft.read", "regulation.read"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Draft legislation access denied")
        if is_sensitive and not await has_permission(db, user_id, "legislation.sensitive.read", "regulation.read"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Sensitive legislation access denied")

        rows = await query_document_relations(doc_slug)
        return [
            {
                "source_doc_slug": str(row.get("source_doc_slug", "")),
                "target_doc_slug": str(row.get("target_doc_slug", "")),
                "edge_type": str(row.get("edge_type", "")),
                "source_title_ar": str(row.get("source_title_ar", "")),
                "target_title_ar": str(row.get("target_title_ar", "")),
            }
            for row in rows
        ]
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch document relations: {exc}",
        ) from exc


@router.get("/legislation/{doc_slug}/conflicts", response_model=list[DocumentRelationOut])
async def get_legislation_conflicts(
    doc_slug: str,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    try:
        doc = await get_document_sections(doc_slug)
        if doc is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

        user_id = str(getattr(request.state, "auth_user_id", "")).strip()
        title_ar = str(doc.get("title_ar", ""))
        title_en = str(doc.get("title_en", ""))
        is_draft, is_sensitive = _doc_access_flags(doc_slug, title_ar, title_en)

        if is_draft and not await has_permission(db, user_id, "legislation.draft.read", "regulation.read"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Draft legislation access denied")
        if is_sensitive and not await has_permission(db, user_id, "legislation.sensitive.read", "regulation.read"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Sensitive legislation access denied")

        rows = await query_document_conflicts(doc_slug)
        return [
            {
                "source_doc_slug": str(row.get("source_doc_slug", "")),
                "target_doc_slug": str(row.get("target_doc_slug", "")),
                "edge_type": str(row.get("edge_type", "")),
                "source_title_ar": str(row.get("source_title_ar", "")),
                "target_title_ar": str(row.get("target_title_ar", "")),
            }
            for row in rows
        ]
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch document conflicts: {exc}",
        ) from exc


@router.get("/legislation/{doc_slug}/versions", response_model=list[DocumentVersionOut])
async def get_legislation_versions(
    doc_slug: str,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    try:
        doc = await get_document_sections(doc_slug)
        if doc is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

        user_id = str(getattr(request.state, "auth_user_id", "")).strip()
        if not user_id or not await has_permission(db, user_id, "regulation.read"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Legislation access denied")

        rows = await query_document_versions(doc_slug)
        return [
            {
                "doc_slug": str(row.get("doc_slug", "")),
                "version_id": str(row.get("version_id", "")),
                "version_label": str(row.get("version_label", "")),
                "issue_date": str(row.get("issue_date", "")),
                "section_id": str(row.get("section_id", "")),
                "section_label": str(row.get("section_label", "")),
            }
            for row in rows
        ]
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch document versions: {exc}",
        ) from exc
