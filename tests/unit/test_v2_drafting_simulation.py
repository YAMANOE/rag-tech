from __future__ import annotations

import pytest

from app.legal_intelligence import drafting, simulation


@pytest.mark.asyncio
async def test_drafting_review_returns_quality_and_findings(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_hybrid(*, query_text: str, query_embedding, top_k: int):
        return [
            {
                "source": "passage_keyword",
                "doc_slug": "law-1",
                "raw_text": "تعارض محتمل مع نص قائم",
                "normalized_text": "تعارض محتمل مع نص قائم",
            }
        ]

    monkeypatch.setattr(drafting, "query_hybrid_context", fake_hybrid)
    payload = await drafting.run_drafting_review(
        draft_text="يجب على الجهة المختصة والسلطة المختصة إصدار القرار وفق ما تراه مناسباً.",
        title="Draft",
        context_doc_slug="law-1",
    )
    assert isinstance(payload["quality_score"], int)
    assert "conflict_findings" in payload
    assert "terminology_findings" in payload


@pytest.mark.asyncio
async def test_simulation_combines_drafting_and_impact(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_review(*, draft_text: str, title, context_doc_slug):
        return {
            "quality_score": 78,
            "conflict_findings": [],
            "overlap_findings": [],
            "terminology_findings": [],
            "structural_findings": [],
            "missing_reference_findings": [],
            "affected_laws": ["law-1"],
            "evidence": [],
            "confidence": {"overall": 0.7, "components": {}},
        }

    def fake_impact(*_args, **_kwargs):
        return {
            "impacts": [
                {
                    "target_doc_slug": "law-2",
                    "severity": "major",
                    "reasoning_text": "impact reason",
                }
            ],
            "confidence": {"overall": 0.66, "components": {}},
        }

    monkeypatch.setattr(simulation, "run_drafting_review", fake_review)
    monkeypatch.setattr(simulation, "build_amendment_impact_analysis", fake_impact)

    payload = await simulation.run_what_if_simulation(
        proposal_text="نص مقترح",
        mode="amendment",
        target_doc_slug="law-1",
    )
    assert payload["summary"]["quality_score"] == 78
    assert payload["summary"]["findings_count"] >= 1

