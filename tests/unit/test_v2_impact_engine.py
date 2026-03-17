from __future__ import annotations

import pytest

from app.legal_intelligence import impact_engine


def _sample_state() -> dict:
    return {
        "documents": [
            {
                "doc_id": "d1",
                "doc_slug": "law-a",
                "title_ar": "قانون أ",
                "title_en": "Law A",
                "doc_type": "law",
                "doc_number": "1",
                "issue_year": "2020",
                "publication_date": "2020-01-01",
                "effective_date": "2020-02-01",
                "status_normalized": "active",
                "primary_topic": "commercial",
                "primary_topic_ar": "تجاري",
            },
            {
                "doc_id": "d2",
                "doc_slug": "law-b",
                "title_ar": "قانون ب",
                "title_en": "Law B",
                "doc_type": "law",
                "doc_number": "2",
                "issue_year": "2018",
                "publication_date": "2018-01-01",
                "effective_date": "2018-02-01",
                "status_normalized": "active",
                "primary_topic": "commercial",
                "primary_topic_ar": "تجاري",
            },
            {
                "doc_id": "d3",
                "doc_slug": "law-c",
                "title_ar": "قانون ج",
                "title_en": "Law C",
                "doc_type": "regulation",
                "doc_number": "3",
                "issue_year": "2021",
                "publication_date": "2021-01-01",
                "effective_date": "2021-02-01",
                "status_normalized": "active",
                "primary_topic": "trade",
                "primary_topic_ar": "تجارة",
            },
        ],
        "versions": [
            {"doc_id": "d1", "doc_slug": "law-a", "version_doc_slug": "law-a", "version_id": "law-a-v1", "effective_from": "2020-02-01", "effective_to": "", "is_current": "true"},
            {"doc_id": "d2", "doc_slug": "law-b", "version_doc_slug": "law-b", "version_id": "law-b-v1", "effective_from": "2018-02-01", "effective_to": "", "is_current": "true"},
            {"doc_id": "d3", "doc_slug": "law-c", "version_doc_slug": "law-c", "version_id": "law-c-v1", "effective_from": "2021-02-01", "effective_to": "", "is_current": "true"},
        ],
        "sections": [],
        "relationships": [
            {"source_doc_id": "d1", "source_doc_slug": "law-a", "target_doc_id": "d2", "target_doc_slug": "law-b", "edge_type": "AMENDS"},
            {"source_doc_id": "d2", "source_doc_slug": "law-b", "target_doc_id": "d3", "target_doc_slug": "law-c", "edge_type": "REFERS_TO"},
        ],
    }


def test_build_amendment_impact_analysis_direct_and_indirect(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(impact_engine, "collect_graph_state", _sample_state)
    payload = impact_engine.build_amendment_impact_analysis("law-a", max_depth=3, include_speculative=True)

    assert payload["summary"]["total_impacts"] >= 2
    impact_types = {item["target_doc_slug"]: item["impact_type"] for item in payload["impacts"]}
    assert impact_types["law-b"] == "direct"
    assert impact_types["law-c"] in {"indirect", "speculative"}
    assert payload["confidence"]["overall"] > 0


def test_build_amendment_impact_analysis_unknown_doc(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(impact_engine, "collect_graph_state", _sample_state)
    with pytest.raises(ValueError):
        impact_engine.build_amendment_impact_analysis("missing-law")

