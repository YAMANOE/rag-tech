from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.postgres import get_db_session
from app.db.repository import has_permission
from app.nebula.retrieval import (
    get_document_sections,
    list_all_documents,
    query_document_conflicts,
    query_document_relations,
    query_document_versions,
)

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


def _build_searchable_text(doc_slug: str, title_ar: str, title_en: str) -> str:
    return f"{doc_slug} {title_ar} {title_en}".lower()


def _doc_access_flags(doc_slug: str, title_ar: str, title_en: str) -> tuple[bool, bool]:
    searchable = _build_searchable_text(doc_slug, title_ar, title_en)
    is_draft = any(keyword in searchable for keyword in settings.draft_keywords)
    is_sensitive = any(keyword in searchable for keyword in settings.sensitive_keywords)
    return is_draft, is_sensitive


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
        docs = await list_all_documents()
        user_id = str(getattr(request.state, "auth_user_id", "")).strip()

        can_read_draft = await has_permission(db, user_id, "legislation.draft.read") if user_id else False
        can_read_sensitive = await has_permission(db, user_id, "legislation.sensitive.read") if user_id else False

        filtered: list[dict[str, Any]] = []
        for d in docs:
            doc_slug = str(d.get("doc_slug", ""))
            title_ar = str(d.get("title_ar", ""))
            title_en = str(d.get("title_en", ""))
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

        if is_draft and not await has_permission(db, user_id, "legislation.draft.read"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Draft legislation access denied")
        if is_sensitive and not await has_permission(db, user_id, "legislation.sensitive.read"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Sensitive legislation access denied")

        return {
            "doc_slug": str(doc.get("doc_slug", doc_slug)),
            "doc_id": str(doc.get("doc_id", "")),
            "title_ar": title_ar,
            "title_en": title_en,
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

        if is_draft and not await has_permission(db, user_id, "legislation.draft.read"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Draft legislation access denied")
        if is_sensitive and not await has_permission(db, user_id, "legislation.sensitive.read"):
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

        if is_draft and not await has_permission(db, user_id, "legislation.draft.read"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Draft legislation access denied")
        if is_sensitive and not await has_permission(db, user_id, "legislation.sensitive.read"):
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
        title_ar = str(doc.get("title_ar", ""))
        title_en = str(doc.get("title_en", ""))
        is_draft, is_sensitive = _doc_access_flags(doc_slug, title_ar, title_en)

        if is_draft and not await has_permission(db, user_id, "legislation.draft.read"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Draft legislation access denied")
        if is_sensitive and not await has_permission(db, user_id, "legislation.sensitive.read"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Sensitive legislation access denied")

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
