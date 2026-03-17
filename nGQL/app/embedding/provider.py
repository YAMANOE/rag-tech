from __future__ import annotations

import asyncio
import time
from typing import Any

from langchain_google_genai import GoogleGenerativeAIEmbeddings
from pydantic import SecretStr

from app.core.config import settings


_clients: dict[str, GoogleGenerativeAIEmbeddings] = {}
_active_model: str | None = None
_unavailable_models_until: dict[str, float] = {}
_throttle_lock = asyncio.Lock()
_last_call_at: float = 0.0


def _is_not_found_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return "404" in text or "not found" in text


def _get_client(model_name: str) -> GoogleGenerativeAIEmbeddings:
    existing = _clients.get(model_name)
    if existing is not None:
        return existing

    if not settings.google_api_key.strip():
        raise RuntimeError("GOOGLE_API_KEY is missing.")

    client = GoogleGenerativeAIEmbeddings(
        model=model_name,
        google_api_key=SecretStr(settings.google_api_key),
        output_dimensionality=settings.nebula_section_embedding_dim,
    )
    _clients[model_name] = client
    return client


async def _throttle(min_interval_seconds: float) -> None:
    global _last_call_at
    min_interval = max(0.0, min_interval_seconds)
    if min_interval <= 0:
        return

    async with _throttle_lock:
        now = time.monotonic()
        elapsed = now - _last_call_at
        if _last_call_at > 0 and elapsed < min_interval:
            await asyncio.sleep(min_interval - elapsed)
        _last_call_at = time.monotonic()


def _ordered_models() -> list[str]:
    now = time.monotonic()
    available = [
        name
        for name in settings.embedding_model_candidates
        if now >= _unavailable_models_until.get(name, 0.0)
    ]
    if _active_model is None:
        return available
    return [_active_model] + [name for name in available if name != _active_model]


async def embed_query(text: str, *, timeout_seconds: float | None = None) -> tuple[str, list[float]]:
    global _active_model

    if settings.disable_embeddings:
        raise RuntimeError("Embeddings disabled by configuration.")

    last_error: Exception | None = None
    last_retryable_error: Exception | None = None
    timeout = timeout_seconds or settings.query_embedding_timeout_seconds

    for model_name in _ordered_models():
        try:
            await _throttle(settings.api_min_interval_seconds)
            client = _get_client(model_name)
            vector = await asyncio.wait_for(client.aembed_query(text), timeout=timeout)
            _active_model = model_name
            return model_name, vector
        except Exception as exc:
            last_error = exc
            if _is_not_found_error(exc):
                _unavailable_models_until[model_name] = time.monotonic() + max(
                    60,
                    settings.embedding_failure_backoff_seconds,
                )
                continue
            last_retryable_error = exc
            continue

    if not _ordered_models():
        raise RuntimeError("No embedding models are currently available.")
    raise RuntimeError(f"Unable to generate query embedding: {last_retryable_error or last_error}")


async def embed_documents(
    texts: list[str],
    *,
    batch_size: int,
    min_interval_seconds: float,
    timeout_seconds: float,
) -> tuple[str, list[list[float]]]:
    global _active_model

    if not texts:
        return "", []
    if settings.disable_embeddings:
        raise RuntimeError("Embeddings disabled by configuration.")

    last_error: Exception | None = None
    last_retryable_error: Exception | None = None

    for model_name in _ordered_models():
        try:
            client = _get_client(model_name)
            vectors: list[list[float]] = []
            for index in range(0, len(texts), max(1, batch_size)):
                batch = texts[index : index + max(1, batch_size)]
                await _throttle(min_interval_seconds)
                batch_vectors = await asyncio.wait_for(
                    asyncio.to_thread(client.embed_documents, batch),
                    timeout=timeout_seconds,
                )
                vectors.extend(batch_vectors)

            if len(vectors) != len(texts):
                raise RuntimeError(
                    f"Embedding response size mismatch: expected={len(texts)} got={len(vectors)}"
                )
            _active_model = model_name
            return model_name, vectors
        except Exception as exc:
            last_error = exc
            if _is_not_found_error(exc):
                _unavailable_models_until[model_name] = time.monotonic() + max(
                    60,
                    settings.embedding_failure_backoff_seconds,
                )
                continue
            last_retryable_error = exc
            continue

    if not _ordered_models():
        raise RuntimeError("No embedding models are currently available.")
    raise RuntimeError(f"Unable to generate document embeddings: {last_retryable_error or last_error}")


async def validate_embedding_provider() -> str | None:
    try:
        model_name, _ = await embed_query("اختبار")
        return model_name
    except Exception:
        return None
