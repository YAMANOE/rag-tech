from __future__ import annotations

import asyncio
import json
import time
from typing import Any

from langchain_core.tools import tool
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from pydantic import SecretStr

from app.core.config import settings
from app.nebula.retrieval import (
    query_sections_by_keyword,
    query_legal_graph_neighbors,
    query_similar_sections_by_embedding,
)


_embeddings_models: dict[str, GoogleGenerativeAIEmbeddings] = {}
_embedding_candidates = [
    "models/gemini-embedding-001",
    "gemini-embedding-001",
    "models/text-embedding-004",
    "text-embedding-004",
]
_active_embedding_model: str | None = None
_embedding_disabled_until: float = 0.0
_embed_call_lock = asyncio.Lock()
_last_embed_call_at: float = 0.0


def _is_not_found_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return "404" in text or "not found" in text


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

    ordered_models = _embedding_candidates
    if _active_embedding_model is not None:
        ordered_models = [_active_embedding_model] + [
            name for name in _embedding_candidates if name != _active_embedding_model
        ]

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
                _embedding_disabled_until = time.monotonic() + max(60, settings.embedding_failure_backoff_seconds)
                break
            continue

    raise RuntimeError(f"Unable to generate embeddings with available models: {last_error}")


@tool
async def vector_search(query: str) -> str:
    """Retrieve top legal sections by semantic vector search."""
    query_text = query.strip()
    if not query_text:
        return json.dumps([], ensure_ascii=False)

    try:
        vector = await _embed_query_with_fallback(query_text)
        rows = await query_similar_sections_by_embedding(vector, top_k=3)
    except Exception:
        rows = await query_sections_by_keyword(query_text, top_k=3)

    normalized_rows: list[dict[str, Any]] = []
    for row in rows:
        normalized_rows.append(
            {
                "source": "vector_search",
                "doc_slug": str(row.get("doc_slug", "")),
                "section_label": str(row.get("section_label", "")),
                "normalized_text": str(row.get("normalized_text", "")),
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
                "target_section_label": str(row.get("target_section_label", "")),
            }
        )

    return json.dumps(normalized_rows, ensure_ascii=False)
