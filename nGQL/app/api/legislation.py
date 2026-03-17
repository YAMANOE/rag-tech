from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.guardrails import clamp_conflict_count
from app.db.postgres import get_db_session
from app.nebula.retrieval import get_document_sections, list_all_documents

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
    doc_number: str = ""
    issue_year: str = ""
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
    publishedAt: str
    conflictCount: int


@router.get("/legislation", response_model=list[DocumentListItem])
async def list_legislation() -> list[dict[str, Any]]:
    """List all legislation documents from NebulaGraph."""
    try:
        docs = await list_all_documents()
        return [
            {
                "doc_slug": str(d.get("doc_slug", "")),
                "doc_id": str(d.get("doc_id", "")),
                "title_ar": str(d.get("title_ar", "")),
                "title_en": str(d.get("title_en", "")),
            }
            for d in docs
            if d.get("doc_slug")
        ]
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to fetch legislation list: {exc}",
        ) from exc


@router.get("/regulations")
async def list_regulations(
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        docs = await list_all_documents()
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
            status_value = str(doc.get("status_normalized", "") or "active").lower()
            if "repeal" in status_value:
                ui_status = "repealed"
            elif "supersed" in status_value or "amend" in status_value:
                ui_status = "superseded"
            elif "draft" in status_value:
                ui_status = "draft"
            else:
                ui_status = "active"

            items.append(
                {
                    "id": str(doc.get("doc_slug", "")),
                    "docSlug": str(doc.get("doc_slug", "")),
                    "titleAr": str(doc.get("title_ar", "")),
                    "titleEn": str(doc.get("title_en", "") or doc.get("title_ar", "")),
                    "status": ui_status,
                    "category": str(doc.get("primary_topic_ar", "") or doc.get("doc_type", "") or "General"),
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
async def get_legislation_detail(doc_slug: str) -> dict[str, Any]:
    """Fetch a specific legislation document with its sections from NebulaGraph."""
    try:
        doc = await get_document_sections(doc_slug)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{doc_slug}' not found in the database.",
            )
        return {
            "doc_slug": str(doc.get("doc_slug", doc_slug)),
            "doc_id": str(doc.get("doc_id", "")),
            "title_ar": str(doc.get("title_ar", "")),
            "title_en": str(doc.get("title_en", "")),
            "doc_type": str(doc.get("doc_type", "")),
            "doc_number": str(doc.get("doc_number", "")),
            "issue_year": str(doc.get("issue_year", "")),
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
