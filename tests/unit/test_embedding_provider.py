from __future__ import annotations

import pytest

from app.embedding import provider


class _Client:
    def __init__(self, *, query_result=None, query_error: Exception | None = None, doc_result=None, doc_error: Exception | None = None):
        self.query_result = query_result
        self.query_error = query_error
        self.doc_result = doc_result
        self.doc_error = doc_error

    async def aembed_query(self, _text: str):
        if self.query_error:
            raise self.query_error
        return self.query_result

    def embed_documents(self, _texts: list[str]):
        if self.doc_error:
            raise self.doc_error
        return self.doc_result


@pytest.mark.asyncio
async def test_embed_query_skips_not_found_models_and_uses_working_candidate(monkeypatch: pytest.MonkeyPatch) -> None:
    provider._unavailable_models_until.clear()
    provider._active_model = None

    async def no_throttle(_interval: float) -> None:
        return None

    def fake_get_client(model_name: str):
        if model_name == "bad":
            return _Client(query_error=RuntimeError("404 not found"))
        return _Client(query_result=[0.1, 0.2])

    monkeypatch.setattr(provider, "_ordered_models", lambda: ["bad", "good"])
    monkeypatch.setattr(provider, "_throttle", no_throttle)
    monkeypatch.setattr(provider, "_get_client", fake_get_client)

    model_name, vector = await provider.embed_query("اختبار", timeout_seconds=1.0)
    assert model_name == "good"
    assert vector == [0.1, 0.2]
    assert provider._unavailable_models_until["bad"] > 0


@pytest.mark.asyncio
async def test_embed_documents_raises_retryable_error_when_no_model_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    provider._unavailable_models_until.clear()
    provider._active_model = None

    async def no_throttle(_interval: float) -> None:
        return None

    def fake_get_client(model_name: str):
        del model_name
        return _Client(doc_error=RuntimeError("429 too many requests"))

    monkeypatch.setattr(provider, "_ordered_models", lambda: ["good"])
    monkeypatch.setattr(provider, "_throttle", no_throttle)
    monkeypatch.setattr(provider, "_get_client", fake_get_client)

    with pytest.raises(RuntimeError) as exc:
        await provider.embed_documents(["نص"], batch_size=1, min_interval_seconds=0.0, timeout_seconds=1.0)
    assert "429" in str(exc.value)
