from __future__ import annotations

import json
from typing import Any

from langchain_core.tools import tool

from app.embedding.provider import embed_query
from app.nebula.retrieval import query_hybrid_context, query_legal_graph_neighbors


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
