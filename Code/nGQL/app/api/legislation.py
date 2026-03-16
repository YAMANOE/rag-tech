from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.nebula.retrieval import get_document_sections, list_all_documents

router = APIRouter(prefix="/api/v1", tags=["legislation"])


class SectionOut(BaseModel):
    section_id: str
    section_label: str
    normalized_text: str


class DocumentDetailOut(BaseModel):
    doc_slug: str
    doc_id: str
    title_ar: str
    title_en: str
    sections: list[SectionOut]


class DocumentListItem(BaseModel):
    doc_slug: str
    doc_id: str
    title_ar: str
    title_en: str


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
            "sections": [
                {
                    "section_id": str(s.get("section_id", "")),
                    "section_label": str(s.get("section_label", "")),
                    "normalized_text": str(s.get("normalized_text", "")),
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
