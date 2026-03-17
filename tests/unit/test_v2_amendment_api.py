from __future__ import annotations

import pytest

from app.api.v2_amendment_impact import (
    AnalyzeAmendmentImpactRequest,
    analyze_amendment_impact,
    get_amendment_impact_by_law,
    get_amendment_impact_by_run,
)
from app.auth.schemas import Principal


class _FakeSession:
    async def commit(self) -> None:
        return None


@pytest.mark.asyncio
async def test_analyze_amendment_impact_returns_run(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_refresh(_db, _snapshot):
        return {"events": 4}

    async def fake_conflicts(_db):
        return {("law-a", "law-b")}

    def fake_build(*_args, **_kwargs):
        return {
            "source_doc_slug": "law-a",
            "summary": {"total_impacts": 1, "direct_impacts": 1, "indirect_impacts": 0, "speculative_impacts": 0},
            "impacts": [
                {
                    "target_doc_slug": "law-b",
                    "target_section_id": None,
                    "impact_type": "direct",
                    "severity": "major",
                    "impact_score": 0.7,
                    "confidence": 0.8,
                    "affected_sectors": ["تجاري"],
                    "stakeholders": ["الجهة التنظيمية"],
                    "reasoning_text": "test",
                    "evidence_refs": [],
                    "review_recommendation": "review",
                }
            ],
            "graph": {"nodes": [], "edges": []},
            "confidence": {"overall": 0.8, "components": {}},
            "explainability": {"trace_id": None, "rules_applied": [], "model_steps": [], "inference_vs_explicit": {}},
            "metrics": {"documents_scanned": 3},
        }

    async def fake_trace(*_args, **_kwargs):
        return "trace-1"

    async def fake_persist(*_args, **_kwargs):
        return "run-1"

    async def fake_audit(*_args, **_kwargs):
        return None

    monkeypatch.setattr("app.api.v2_amendment_impact.build_legal_event_snapshot", lambda: {"events": []})
    monkeypatch.setattr("app.api.v2_amendment_impact.refresh_legal_event_snapshot", fake_refresh)
    monkeypatch.setattr("app.api.v2_amendment_impact._get_open_conflict_pairs", fake_conflicts)
    monkeypatch.setattr("app.api.v2_amendment_impact.build_amendment_impact_analysis", fake_build)
    monkeypatch.setattr("app.api.v2_amendment_impact.record_decision_trace", fake_trace)
    monkeypatch.setattr("app.api.v2_amendment_impact.persist_amendment_impact_run", fake_persist)
    monkeypatch.setattr("app.api.v2_amendment_impact.log_audit", fake_audit)

    payload = await analyze_amendment_impact(
        AnalyzeAmendmentImpactRequest(source_doc_slug="law-a", max_depth=3, include_speculative=True),
        principal=Principal(
            userId="u1",
            email="admin@example.com",
            fullName="Admin",
            roles=["admin"],
            permissions=["impact.analyze"],
        ),
        db=_FakeSession(),
    )
    assert payload["run_id"] == "run-1"
    assert payload["summary"]["total_impacts"] == 1


@pytest.mark.asyncio
async def test_get_run_and_law_history(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_get_run(_db, run_id: str):
        return {"run_id": run_id, "impacts": []}

    async def fake_get_law(_db, doc_slug: str, limit: int):
        return {"doc_slug": doc_slug, "runs": [], "impacts": [], "limit": limit}

    monkeypatch.setattr("app.api.v2_amendment_impact.get_amendment_impact_run", fake_get_run)
    monkeypatch.setattr("app.api.v2_amendment_impact.list_amendment_impact_law_history", fake_get_law)

    principal = Principal(
        userId="u1",
        email="viewer@example.com",
        fullName="Viewer",
        roles=["viewer"],
        permissions=["impact.read"],
    )
    run_payload = await get_amendment_impact_by_run("run-5", principal, _FakeSession())
    assert run_payload["run_id"] == "run-5"

    law_payload = await get_amendment_impact_by_law("law-a", limit=5, _=principal, db=_FakeSession())
    assert law_payload["doc_slug"] == "law-a"

