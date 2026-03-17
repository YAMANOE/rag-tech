from __future__ import annotations

from typing import Any

import pytest

from app.api.dashboard import dashboard_stats
from app.auth.schemas import Principal


class _FakeResult:
    def __init__(
        self,
        *,
        one: dict[str, Any] | None = None,
        first: dict[str, Any] | None = None,
        all_rows: list[Any] | None = None,
    ) -> None:
        self._one = one
        self._first = first
        self._all_rows = all_rows or []

    def mappings(self) -> "_FakeResult":
        return self

    def one(self) -> dict[str, Any]:
        return self._one or {}

    def first(self) -> dict[str, Any] | None:
        return self._first

    def all(self) -> list[Any]:
        return self._all_rows


class _FakeSession:
    def __init__(self) -> None:
        self._calls = 0

    async def execute(self, *_args, **_kwargs):
        self._calls += 1
        match self._calls:
            case 1:
                return _FakeResult(
                    one={
                        "total_users": 3,
                        "active_users": 2,
                        "active_sessions": 1,
                        "open_conflicts": 4,
                        "resolved_conflicts": 2,
                        "recent_audit_count": 7,
                        "total_passages": 100,
                        "embedded_passages": 75,
                        "pending_embedding_jobs": 20,
                        "failed_embedding_jobs": 5,
                        "avg_latency_ms": 333.0,
                    }
                )
            case 2:
                return _FakeResult(
                    first={
                        "run_id": "run-1",
                        "dataset": "sample",
                        "status": "completed",
                        "files_processed": 3,
                        "documents_processed": 3,
                        "sections_processed": 12,
                        "passages_created": 20,
                        "jobs_enqueued": 20,
                        "started_at": None,
                        "finished_at": None,
                    }
                )
            case 3:
                return _FakeResult(all_rows=[type("Row", (), {"role_code": "viewer", "total": 2})()])
            case 4:
                return _FakeResult(all_rows=[type("Row", (), {"severity": "major", "total": 4})()])
            case 5:
                return _FakeResult(all_rows=[type("Row", (), {"day": "2026-03-17", "total": 2})()])
            case 6:
                return _FakeResult(all_rows=[type("Row", (), {"day": "2026-03-17", "total": 5})()])
            case 7:
                return _FakeResult(
                    all_rows=[
                        type(
                            "Row",
                            (),
                            {
                                "doc_slug": "law-1",
                                "title_ar": "قانون التجارة",
                                "total": 12,
                            },
                        )()
                    ]
                )
            case _:
                raise AssertionError("Unexpected execute call")


@pytest.mark.asyncio
async def test_dashboard_stats_includes_indexing_metrics(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_list_all_documents():
        return [{"doc_slug": "law-1", "publication_date": "2020-01-01"}]

    monkeypatch.setattr("app.api.dashboard.list_all_documents", fake_list_all_documents)

    payload = await dashboard_stats(
        _=Principal(userId="u1", email="admin@example.com", fullName="Admin", roles=["admin"], permissions=["user.read"]),
        db=_FakeSession(),
    )
    assert payload["indexing"]["totalPassages"] == 100
    assert payload["indexing"]["embeddedPassages"] == 75
    assert payload["indexing"]["coveragePercent"] == 75.0
    assert payload["indexing"]["latestIngestionRun"]["status"] == "completed"
