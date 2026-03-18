from __future__ import annotations

import json
from typing import Any

from langchain_core.tools import tool

from app.embedding.provider import embed_query
from app.nebula.retrieval import (
    query_document_conflicts,
    query_document_relations,
    query_hybrid_context,
    query_legal_graph_neighbors,
    query_sections_by_keyword,
)


async def _query_document_chronology(doc_slug: str) -> list[dict[str, Any]]:
    rows = await query_document_relations(doc_slug)
    chronology_edges = {"AMENDS", "REPEALS", "SUPERSEDES"}
    return [row for row in rows if str(row.get("edge_type", "")).upper() in chronology_edges]


@tool
async def vector_search(query: str) -> str:
    """Retrieve grounded legal context from metadata, semantic passage search, and keyword passage search."""
    query_text = query.strip()
    if not query_text:
        return json.dumps([], ensure_ascii=False)

    query_vector: list[float] | None = None
    try:
        _, query_vector = await embed_query(query_text)
    except Exception:
        query_vector = None

    rows = await query_hybrid_context(query_text=query_text, query_embedding=query_vector, top_k=6)

    normalized_rows: list[dict[str, Any]] = []
    for row in rows:
        normalized_rows.append(
            {
                "source": str(row.get("source", "vector_search")),
                "doc_id": str(row.get("doc_id", "")),
                "doc_slug": str(row.get("doc_slug", "")),
                "title_ar": str(row.get("title_ar", "")),
                "title_en": str(row.get("title_en", "")),
                "section_id": str(row.get("section_id", "")),
                "passage_id": str(row.get("passage_id", "")),
                "section_label": str(row.get("section_label", "")),
                "section_type": str(row.get("section_type", "")),
                "section_number": str(row.get("section_number", "")),
                "raw_text": str(row.get("raw_text", "")),
                "normalized_text": str(row.get("normalized_text", "")),
                "score": float(row.get("score", 0.0)),
            }
        )

    return json.dumps(normalized_rows, ensure_ascii=False)


@tool
async def graph_traversal(node_ref: str) -> str:
    """Traverse legal relation edges for a document or section reference."""
    ref = node_ref.strip()
    if not ref:
        return json.dumps([], ensure_ascii=False)

    rows = await query_legal_graph_neighbors(ref, max_hops=2)
    normalized_rows: list[dict[str, Any]] = []
    for row in rows:
        normalized_rows.append(
            {
                "source": "graph_traversal",
                "source_id": str(row.get("source_id", "")),
                "edge_type": str(row.get("edge_type", "")),
                "target_id": str(row.get("target_id", "")),
                "target_doc_slug": str(row.get("target_doc_slug", "")),
                "target_title_ar": str(row.get("target_title_ar", "")),
                "target_section_label": str(row.get("target_section_label", "")),
            }
        )

    return json.dumps(normalized_rows, ensure_ascii=False)


@tool
async def chronology_checker(query: str) -> str:
    """Resolve amendment chronology to identify the latest active related legislation."""
    query_text = query.strip()
    if not query_text:
        return json.dumps([], ensure_ascii=False)

    seed_docs = await query_hybrid_context(query_text=query_text, query_embedding=None, top_k=8)
    doc_slugs = {
        str(item.get("doc_slug", "")).strip()
        for item in seed_docs
        if isinstance(item, dict)
    }
    if not doc_slugs:
        keyword_seed = await query_sections_by_keyword(query_text, top_k=5)
        doc_slugs = {
            str(item.get("doc_slug", "")).strip()
            for item in keyword_seed
            if isinstance(item, dict)
        }
    doc_slugs = {slug for slug in doc_slugs if slug}

    chronology_rows: list[dict[str, Any]] = []
    for slug in list(doc_slugs)[:5]:
        rows = await _query_document_chronology(slug)
        chronology_rows.extend(rows)

    normalized: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for row in chronology_rows:
        source_slug = str(row.get("source_doc_slug", ""))
        target_slug = str(row.get("target_doc_slug", ""))
        edge_type = str(row.get("edge_type", ""))
        key = (source_slug, edge_type, target_slug)
        if key in seen:
            continue
        seen.add(key)
        normalized.append(
            {
                "source": "chronology_checker",
                "doc_slug": source_slug,
                "related_doc_slug": target_slug,
                "target_doc_slug": target_slug,
                "edge_type": edge_type,
                "title_ar": str(row.get("source_title_ar", "")),
                "target_title_ar": str(row.get("target_title_ar", "")),
                "note": "تحقق من أحدث النسخ المعدِّلة/الناسخة قبل اعتماد الحكم القانوني.",
            }
        )

    return json.dumps(normalized, ensure_ascii=False)


@tool
async def conflict_checker(query: str) -> str:
    """Discover potential legal conflicts (amend/repeal/supersede relations) for query-relevant documents."""
    query_text = query.strip()
    if not query_text:
        return json.dumps([], ensure_ascii=False)

    seed_docs = await query_sections_by_keyword(query_text, top_k=5)
    doc_slugs = {
        str(item.get("doc_slug", "")).strip()
        for item in seed_docs
        if isinstance(item, dict)
    }
    doc_slugs = {slug for slug in doc_slugs if slug}

    conflict_rows: list[dict[str, Any]] = []
    for slug in list(doc_slugs)[:5]:
        rows = await query_document_conflicts(slug)
        conflict_rows.extend(rows)

    normalized: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for row in conflict_rows:
        source_slug = str(row.get("source_doc_slug", ""))
        target_slug = str(row.get("target_doc_slug", ""))
        edge_type = str(row.get("edge_type", ""))
        key = (source_slug, edge_type, target_slug)
        if key in seen:
            continue
        seen.add(key)

        normalized.append(
            {
                "source": "conflict_checker",
                "doc_slug": source_slug,
                "related_doc_slug": target_slug,
                "edge_type": edge_type,
                "conflict_flag": edge_type in {"REPEALS", "SUPERSEDES", "AMENDS"},
                "note": "تحقق من التعارض/النسخ عبر تحليل تاريخ النفاذ والسياق التشريعي.",
            }
        )

    return json.dumps(normalized, ensure_ascii=False)
