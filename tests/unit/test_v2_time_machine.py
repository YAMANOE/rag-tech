from __future__ import annotations

import pytest

from app.api.v2_time_machine import get_as_of_state, get_law_timeline
from app.auth.schemas import Principal
from app.legal_intelligence import time_machine


class _FakeSession:
    async def commit(self) -> None:
        return None


def _sample_state() -> dict:
    return {
        "documents": [
            {
                "doc_id": "d1",
                "doc_slug": "law-a",
                "title_ar": "قانون أ",
                "title_en": "Law A",
                "publication_date": "2020-01-01",
                "effective_date": "2020-02-01",
            }
        ],
        "versions": [
            {"doc_id": "d1", "doc_slug": "law-a", "version_doc_slug": "law-a", "version_id": "law-a-v1", "version_number": "1", "version_type": "base", "effective_from": "2020-02-01", "effective_to": "2021-01-01", "is_current": "false"},
            {"doc_id": "d1", "doc_slug": "law-a", "version_doc_slug": "law-a", "version_id": "law-a-v2", "version_number": "2", "version_type": "amendment", "effective_from": "2021-01-02", "effective_to": "", "is_current": "true"},
        ],
        "sections": [],
        "relationships": [],
    }


def test_resolve_as_of_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(time_machine, "collect_graph_state", _sample_state)
    payload = time_machine.resolve_as_of_version("law-a", "2020-06-15")
    assert payload["active_version"]["version_id"] == "law-a-v1"


@pytest.mark.asyncio
async def test_timeline_api_returns_trace(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_trace(*_args, **_kwargs):
        return "trace-1"

    async def fake_audit(*_args, **_kwargs):
        return None

    monkeypatch.setattr("app.api.v2_time_machine.build_law_timeline", lambda _slug: {"doc_slug": "law-a", "versions": [], "events": []})
    monkeypatch.setattr("app.api.v2_time_machine.record_decision_trace", fake_trace)
    monkeypatch.setattr("app.api.v2_time_machine.log_audit", fake_audit)

    principal = Principal(
        userId="u1",
        email="viewer@example.com",
        fullName="Viewer",
        roles=["viewer"],
        permissions=["timeline.read"],
    )
    payload = await get_law_timeline("law-a", principal=principal, db=_FakeSession())
    assert payload["explainability"]["trace_id"] == "trace-1"


@pytest.mark.asyncio
async def test_as_of_api(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_audit(*_args, **_kwargs):
        return None

    monkeypatch.setattr(
        "app.api.v2_time_machine.resolve_as_of_version",
        lambda _slug, _as_of: {
            "doc_slug": "law-a",
            "as_of_date": "2020-01-01",
            "active_version": {"version_id": "law-a-v1"},
            "confidence": {"overall": 0.9, "components": {}},
        },
    )
    monkeypatch.setattr("app.api.v2_time_machine.log_audit", fake_audit)
    principal = Principal(
        userId="u1",
        email="viewer@example.com",
        fullName="Viewer",
        roles=["viewer"],
        permissions=["timeline.read"],
    )
    payload = await get_as_of_state("law-a", "2020-01-01", principal, _FakeSession())
    assert payload["active_version"]["version_id"] == "law-a-v1"

