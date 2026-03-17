from __future__ import annotations

import json
<<<<<<< HEAD
=======
import re
import time
>>>>>>> origin/khaled
from typing import Any

from langchain_core.tools import tool

<<<<<<< HEAD
from app.embedding.provider import embed_query
from app.nebula.retrieval import query_hybrid_context, query_legal_graph_neighbors
=======
from app.core.config import settings
from app.nebula.retrieval import (
    query_document_conflicts,
    query_document_chronology,
    query_sections_by_keyword,
    query_legal_graph_neighbors,
    query_similar_sections_by_embedding,
)


_embeddings_models: dict[str, GoogleGenerativeAIEmbeddings] = {}
_embedding_candidates = settings.embedding_models
_unsupported_embedding_models: set[str] = set()
_active_embedding_model: str | None = None
_embedding_disabled_until: float = 0.0
_embed_call_lock = asyncio.Lock()
_last_embed_call_at: float = 0.0
_en_to_ar_legal_hints = {
    "bribery": "رشوة",
    "bribe": "رشوة",
    "penalty": "عقوبة",
    "punishment": "عقوبة",
    "law": "قانون",
    "article": "مادة",
    "criminal": "جنائي",
    "crime": "جريمة",
    "constitution": "دستور",
    "amendment": "تعديل",
}


def _section_key(row: dict[str, Any]) -> tuple[str, str]:
    return (
        str(row.get("doc_slug", "")).strip(),
        str(row.get("section_label", "")).strip(),
    )


def _normalize_search_row(row: dict[str, Any], source: str) -> dict[str, Any]:
    raw_text = str(row.get("raw_text", "")).strip()
    normalized_text = str(row.get("normalized_text", "")).strip()
    best_text = raw_text if raw_text else normalized_text
    return {
        "source": source,
        "doc_slug": str(row.get("doc_slug", "")),
        "section_label": str(row.get("section_label", "")),
        "normalized_text": best_text,
        "raw_text": raw_text,
        "text_source": "raw_text" if raw_text else "normalized_text",
    }


def _hybrid_merge_rows(
    semantic_rows: list[dict[str, Any]],
    keyword_rows: list[dict[str, Any]],
    semantic_weight: float,
    keyword_weight: float,
    top_k: int,
) -> list[dict[str, Any]]:
    scores: dict[tuple[str, str], float] = {}
    by_key: dict[tuple[str, str], dict[str, Any]] = {}

    for rank, row in enumerate(semantic_rows, start=1):
        key = _section_key(row)
        if not any(key):
            continue
        scores[key] = scores.get(key, 0.0) + (semantic_weight / rank)
        if key not in by_key:
            by_key[key] = _normalize_search_row(row, source="hybrid_search")

    for rank, row in enumerate(keyword_rows, start=1):
        key = _section_key(row)
        if not any(key):
            continue
        scores[key] = scores.get(key, 0.0) + (keyword_weight / rank)
        if key not in by_key:
            by_key[key] = _normalize_search_row(row, source="hybrid_search")

    ordered_keys = sorted(
        scores.keys(),
        key=lambda k: (
            -scores[k],
            str(by_key.get(k, {}).get("doc_slug", "")),
            str(by_key.get(k, {}).get("section_label", "")),
        ),
    )
    return [by_key[key] for key in ordered_keys[:top_k]]


def _augment_semantic_query(query_text: str) -> str:
    if not re.search(r"[A-Za-z]", query_text):
        return query_text

    lowered = query_text.lower()
    hints: list[str] = []
    for en_term, ar_term in _en_to_ar_legal_hints.items():
        if en_term in lowered and ar_term not in hints:
            hints.append(ar_term)

    if not hints:
        return query_text

    return f"{query_text} {' '.join(hints)}"


def _is_not_found_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return "404" in text or "not found" in text


def _is_backoff_worthy_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return (
        "429" in text
        or "quota" in text
        or "resource_exhausted" in text
        or "rate limit" in text
    )


async def _throttle_embed_calls() -> None:
    global _last_embed_call_at

    min_interval = max(0.0, settings.api_min_interval_seconds)
    if min_interval <= 0:
        return

    async with _embed_call_lock:
        now = time.monotonic()
        elapsed = now - _last_embed_call_at
        if _last_embed_call_at > 0 and elapsed < min_interval:
            await asyncio.sleep(min_interval - elapsed)
        _last_embed_call_at = time.monotonic()


def _get_embeddings(model_name: str) -> GoogleGenerativeAIEmbeddings:
    existing = _embeddings_models.get(model_name)
    if existing is not None:
        return existing

    if not settings.google_api_key.strip():
        raise RuntimeError(
            "GOOGLE_API_KEY is missing. Set it in root .env before calling /api/v1/chat."
        )

    client = GoogleGenerativeAIEmbeddings(
        model=model_name,
        google_api_key=SecretStr(settings.google_api_key),
        output_dimensionality=768,
    )
    _embeddings_models[model_name] = client
    return client


async def _embed_query_with_fallback(query_text: str) -> list[float]:
    if settings.disable_embeddings:
        raise RuntimeError("Embeddings disabled by configuration; using keyword retrieval.")

    global _embedding_disabled_until
    if time.monotonic() < _embedding_disabled_until:
        raise RuntimeError("Embeddings temporarily disabled after provider failures; using keyword retrieval.")

    global _active_embedding_model

    ordered_models = [name for name in _embedding_candidates if name not in _unsupported_embedding_models]
    if not ordered_models:
        raise RuntimeError("No supported embedding models available; using keyword retrieval.")

    if _active_embedding_model is not None:
        ordered_models = [_active_embedding_model] + [
            name for name in _embedding_candidates if name != _active_embedding_model
        ]
        ordered_models = [name for name in ordered_models if name not in _unsupported_embedding_models]

    last_error: Exception | None = None
    for model_name in ordered_models:
        try:
            await _throttle_embed_calls()
            client = _get_embeddings(model_name)
            vector = await client.aembed_query(query_text)
            _active_embedding_model = model_name
            return vector
        except Exception as exc:
            last_error = exc
            if _is_not_found_error(exc):
                _unsupported_embedding_models.add(model_name)
                continue
            if _is_backoff_worthy_error(exc):
                _embedding_disabled_until = time.monotonic() + max(60, settings.embedding_failure_backoff_seconds)
                break
            continue

    raise RuntimeError(f"Unable to generate embeddings with available models: {last_error}")
>>>>>>> origin/khaled


@tool
async def vector_search(query: str) -> str:
<<<<<<< HEAD
    """Retrieve grounded legal context from metadata, semantic passage search, and keyword passage search."""
=======
    """Retrieve top legal sections using hybrid rank: 80% semantic + 20% keyword."""
>>>>>>> origin/khaled
    query_text = query.strip()
    if not query_text:
        return json.dumps([], ensure_ascii=False)

<<<<<<< HEAD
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
=======
    semantic_rows: list[dict[str, Any]] = []
    keyword_rows: list[dict[str, Any]] = []

    try:
        semantic_query = _augment_semantic_query(query_text)
        vector = await _embed_query_with_fallback(semantic_query)
        semantic_rows = await query_similar_sections_by_embedding(vector, top_k=5)
    except Exception:
        semantic_rows = []

    keyword_rows = await query_sections_by_keyword(query_text, top_k=5)

    if not semantic_rows and not keyword_rows:
        return json.dumps([], ensure_ascii=False)

    normalized_total = settings.search_semantic_weight + settings.search_keyword_weight
    semantic_weight = settings.search_semantic_weight
    keyword_weight = settings.search_keyword_weight
    if normalized_total > 0:
        semantic_weight = semantic_weight / normalized_total
        keyword_weight = keyword_weight / normalized_total

    rows = _hybrid_merge_rows(
        semantic_rows=semantic_rows,
        keyword_rows=keyword_rows,
        semantic_weight=semantic_weight,
        keyword_weight=keyword_weight,
        top_k=5,
    )

    if not rows:
        fallback_rows = semantic_rows or keyword_rows
        rows = [_normalize_search_row(row, source="hybrid_search") for row in fallback_rows[:5]]

    return json.dumps(rows, ensure_ascii=False)


@tool
async def keyword_search(query: str) -> str:
    """Retrieve top legal sections by keyword fallback search."""
    query_text = query.strip()
    if not query_text:
        return json.dumps([], ensure_ascii=False)

    rows = await query_sections_by_keyword(query_text, top_k=5)

    if not rows:
        simplified = " ".join(
            part
            for part in query_text.replace("؟", " ").replace("?", " ").split()
            if len(part) >= 2
        )
        if simplified and simplified != query_text:
            rows = await query_sections_by_keyword(simplified, top_k=5)

    normalized_rows: list[dict[str, Any]] = []
    for row in rows:
        normalized_rows.append(_normalize_search_row(row, source="keyword_search"))
>>>>>>> origin/khaled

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

    seed_docs = await query_sections_by_keyword(query_text, top_k=5)
    doc_slugs = {
        str(item.get("doc_slug", "")).strip()
        for item in seed_docs
        if isinstance(item, dict)
    }
    doc_slugs = {slug for slug in doc_slugs if slug}

    chronology_rows: list[dict[str, Any]] = []
    for slug in list(doc_slugs)[:5]:
        rows = await query_document_chronology(slug)
        chronology_rows.extend(rows)

    normalized: list[dict[str, Any]] = []
    for row in chronology_rows:
        normalized.append(
            {
                "source": "chronology_checker",
                "doc_slug": str(row.get("source_doc_slug", "")),
                "related_doc_slug": str(row.get("target_doc_slug", "")),
                "edge_type": str(row.get("edge_type", "")),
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
