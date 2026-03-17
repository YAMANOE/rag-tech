from __future__ import annotations

from copy import deepcopy

import pytest

from app.conflicts import engine


def _doc(
    doc_id: str,
    doc_slug: str,
    *,
    title_ar: str = "عنوان",
    doc_type: str = "law",
    doc_number: str = "10",
    issue_year: str = "2020",
    status_normalized: str = "active",
    legal_basis_text: str = "",
    primary_topic: str = "trade",
) -> dict[str, str]:
    return {
        "doc_id": doc_id,
        "doc_slug": doc_slug,
        "title_ar": title_ar,
        "title_en": "",
        "doc_type": doc_type,
        "doc_number": doc_number,
        "issue_year": issue_year,
        "publication_date": "2020-01-01",
        "effective_date": "2020-01-01",
        "status": status_normalized,
        "status_normalized": status_normalized,
        "legal_basis_text": legal_basis_text,
        "primary_topic": primary_topic,
        "primary_topic_ar": "تجارة",
    }


def _state(
    *,
    documents: list[dict] | None = None,
    versions: list[dict] | None = None,
    sections: list[dict] | None = None,
    relationships: list[dict] | None = None,
) -> dict[str, list[dict]]:
    return {
        "documents": documents or [],
        "versions": versions or [],
        "sections": sections or [],
        "relationships": relationships or [],
    }


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("active", "active"),
        ("النظام نافذ", "active"),
        ("repealed", "repealed"),
        ("", "unknown"),
    ],
)
def test_normalize_status(value: str, expected: str) -> None:
    assert engine._normalize_status(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2020-01-01", "2020-01-01"),
        ("2020-01-01T12:00:00Z", "2020-01-01"),
        ("invalid", None),
        ("", None),
    ],
)
def test_parse_date(value: str, expected: str | None) -> None:
    parsed = engine._parse_date(value)
    assert (parsed.isoformat() if parsed else None) == expected


def test_score_reaches_critical_with_active_related_docs() -> None:
    source_doc = _doc("1", "law-1", primary_topic="trade")
    target_doc = _doc("2", "law-2", primary_topic="trade")
    score, severity = engine._score("supersession_overlap", source_doc, target_doc, contradictory=True)
    assert score >= 70
    assert severity == "critical"


def test_conflict_key_joins_parts() -> None:
    assert engine._conflict_key("duplicate_identity", "1", "2") == "duplicate_identity|1|2"


def test_build_record_contains_expected_fields() -> None:
    record = engine._build_record(
        "duplicate_identity",
        _doc("1", "law-1"),
        _doc("2", "law-2"),
        "summary",
        [{"kind": "identity"}],
    )
    assert record["conflict_type"] == "duplicate_identity"
    assert record["source_doc_slug"] == "law-1"
    assert record["target_doc_slug"] == "law-2"
    assert record["evidence"] == [{"kind": "identity"}]


def test_build_conflicts_detects_duplicate_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    state = _state(
        documents=[
            _doc("1", "law-2020-10", title_ar="قانون أ", doc_number="10", issue_year="2020"),
            _doc("2", "law-2020-10-duplicate", title_ar="قانون ب", doc_number="10", issue_year="2020"),
        ]
    )
    monkeypatch.setattr(engine, "collect_graph_state", lambda: deepcopy(state))
    conflicts, stats = engine.build_conflicts()
    assert any(item["conflict_type"] == "duplicate_identity" for item in conflicts)
    assert stats["documents"] == 2


def test_build_conflicts_detects_missing_legal_basis_link(monkeypatch: pytest.MonkeyPatch) -> None:
    state = _state(documents=[_doc("1", "law-1", legal_basis_text="استناداً إلى ...")])
    monkeypatch.setattr(engine, "collect_graph_state", lambda: deepcopy(state))
    conflicts, _ = engine.build_conflicts()
    assert any(item["conflict_type"] == "missing_legal_basis_link" for item in conflicts)


def test_build_conflicts_detects_structural_orphan_version(monkeypatch: pytest.MonkeyPatch) -> None:
    state = _state(
        documents=[_doc("1", "law-1")],
        versions=[{"doc_id": "1", "version_id": "v1", "is_current": True, "effective_from": "2020-01-01", "effective_to": ""}],
    )
    monkeypatch.setattr(engine, "collect_graph_state", lambda: deepcopy(state))
    conflicts, _ = engine.build_conflicts()
    assert any(item["conflict_type"] == "structural_orphan_version" for item in conflicts)


def test_build_conflicts_detects_multiple_current_versions(monkeypatch: pytest.MonkeyPatch) -> None:
    state = _state(
        documents=[_doc("1", "law-1")],
        versions=[
            {"doc_id": "1", "version_id": "v1", "is_current": True, "effective_from": "2020-01-01", "effective_to": ""},
            {"doc_id": "1", "version_id": "v2", "is_current": True, "effective_from": "2020-02-01", "effective_to": ""},
        ],
        sections=[{"section_id": "s1", "version_id": "v1", "parent_section_id": ""}, {"section_id": "s2", "version_id": "v2", "parent_section_id": ""}],
    )
    monkeypatch.setattr(engine, "collect_graph_state", lambda: deepcopy(state))
    conflicts, _ = engine.build_conflicts()
    assert any(item["conflict_type"] == "version_overlap" for item in conflicts)


def test_build_conflicts_detects_overlapping_version_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    state = _state(
        documents=[_doc("1", "law-1")],
        versions=[
            {"doc_id": "1", "version_id": "v1", "is_current": False, "effective_from": "2020-01-01", "effective_to": "2020-06-01"},
            {"doc_id": "1", "version_id": "v2", "is_current": False, "effective_from": "2020-05-01", "effective_to": "2020-12-01"},
        ],
        sections=[{"section_id": "s1", "version_id": "v1", "parent_section_id": ""}, {"section_id": "s2", "version_id": "v2", "parent_section_id": ""}],
    )
    monkeypatch.setattr(engine, "collect_graph_state", lambda: deepcopy(state))
    conflicts, _ = engine.build_conflicts()
    assert any(item["conflict_type"] == "version_overlap" for item in conflicts)


def test_build_conflicts_detects_contradictory_relation_pair(monkeypatch: pytest.MonkeyPatch) -> None:
    state = _state(
        documents=[_doc("1", "law-1"), _doc("2", "law-2")],
        relationships=[
            {"source_doc_id": "1", "target_doc_id": "2", "edge_type": "AMENDS"},
            {"source_doc_id": "1", "target_doc_id": "2", "edge_type": "REPEALS"},
        ],
    )
    monkeypatch.setattr(engine, "collect_graph_state", lambda: deepcopy(state))
    conflicts, _ = engine.build_conflicts()
    assert any(item["conflict_type"] == "contradictory_relation_pair" for item in conflicts)


def test_build_conflicts_detects_circular_relation(monkeypatch: pytest.MonkeyPatch) -> None:
    state = _state(
        documents=[_doc("1", "law-1"), _doc("2", "law-2")],
        relationships=[
            {"source_doc_id": "1", "target_doc_id": "2", "edge_type": "AMENDS"},
            {"source_doc_id": "2", "target_doc_id": "1", "edge_type": "REPEALS"},
        ],
    )
    monkeypatch.setattr(engine, "collect_graph_state", lambda: deepcopy(state))
    conflicts, _ = engine.build_conflicts()
    assert any(item["conflict_type"] == "circular_relation" for item in conflicts)


def test_build_conflicts_detects_supersession_overlap(monkeypatch: pytest.MonkeyPatch) -> None:
    state = _state(
        documents=[_doc("1", "law-1", status_normalized="active"), _doc("2", "law-2", status_normalized="active")],
        relationships=[{"source_doc_id": "1", "target_doc_id": "2", "edge_type": "SUPERSEDES"}],
    )
    monkeypatch.setattr(engine, "collect_graph_state", lambda: deepcopy(state))
    conflicts, _ = engine.build_conflicts()
    assert any(item["conflict_type"] == "supersession_overlap" for item in conflicts)


def test_build_conflicts_detects_orphan_reference_target(monkeypatch: pytest.MonkeyPatch) -> None:
    target = _doc("2", "law-2", title_ar="")
    target["title_en"] = ""
    state = _state(
        documents=[_doc("1", "law-1"), target],
        relationships=[{"source_doc_id": "1", "target_doc_id": "2", "edge_type": "REFERS_TO"}],
    )
    monkeypatch.setattr(engine, "collect_graph_state", lambda: deepcopy(state))
    conflicts, _ = engine.build_conflicts()
    assert any(item["conflict_type"] == "orphan_reference_target" for item in conflicts)

