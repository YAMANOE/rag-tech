from __future__ import annotations

import pytest

from app.embedding import worker


class _SessionContext:
    def __init__(self) -> None:
        self.committed = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False

    async def commit(self) -> None:
        self.committed += 1


@pytest.mark.asyncio
async def test_process_embedding_jobs_once_success(monkeypatch: pytest.MonkeyPatch) -> None:
    jobs = [
        {
            "passage_id": "p1",
            "normalized_text": "نص قانوني",
            "content_hash": "hash-1",
            "attempt_count": 1,
        }
    ]
    sessions = [_SessionContext(), _SessionContext()]
    session_iter = iter(sessions)

    monkeypatch.setattr(worker, "AsyncSessionLocal", lambda: next(session_iter))

    async def fake_claim(session, *, limit: int):
        assert limit == worker.settings.background_embed_batch_size
        return jobs

    async def fake_embed(texts, *, batch_size: int, min_interval_seconds: float, timeout_seconds: float):
        assert texts == ["نص قانوني"]
        return "models/gemini-embedding-001", [[0.1, 0.2]]

    async def fake_completed(session, *, completed):
        assert completed[0]["passage_id"] == "p1"

    def fake_update_passages(updates):
        assert updates[0]["passage_id"] == "p1"

    monkeypatch.setattr(worker, "claim_embedding_jobs", fake_claim)
    monkeypatch.setattr(worker, "embed_documents", fake_embed)
    monkeypatch.setattr(worker, "mark_embedding_jobs_completed", fake_completed)
    monkeypatch.setattr(worker, "update_passage_embeddings", fake_update_passages)

    processed = await worker.process_embedding_jobs_once()
    assert processed == 1


@pytest.mark.asyncio
async def test_process_embedding_jobs_once_failure_marks_jobs(monkeypatch: pytest.MonkeyPatch) -> None:
    jobs = [{"passage_id": "p1", "normalized_text": "نص", "content_hash": "hash-1", "attempt_count": 1}]
    sessions = [_SessionContext(), _SessionContext()]
    session_iter = iter(sessions)
    called: dict[str, object] = {}

    monkeypatch.setattr(worker, "AsyncSessionLocal", lambda: next(session_iter))

    async def fake_claim(session, *, limit: int):
        return jobs

    async def failing_embed(*_args, **_kwargs):
        raise RuntimeError("provider down")

    async def fake_failed(session, *, failed_jobs, error_message: str):
        called["failed_jobs"] = failed_jobs
        called["error_message"] = error_message

    monkeypatch.setattr(worker, "claim_embedding_jobs", fake_claim)
    monkeypatch.setattr(worker, "embed_documents", failing_embed)
    monkeypatch.setattr(worker, "mark_embedding_jobs_failed", fake_failed)

    processed = await worker.process_embedding_jobs_once()
    assert processed == 0
    assert called["failed_jobs"] == jobs
    assert "provider down" in str(called["error_message"])
