from __future__ import annotations

import pytest

from app.nebula import retrieval


def test_coerce_value_extracts_scalar_types() -> None:
    assert retrieval._coerce_value({"sVal": "law-1"}) == "law-1"
    assert retrieval._coerce_value({"iVal": 12}) == 12
    assert retrieval._coerce_value({"bVal": True}) is True


def test_extract_rows_handles_string_and_integer_values() -> None:
    payload = {
        "results": [
            {
                "columns": ["doc_slug", "display_order"],
                "data": [{"row": [{"sVal": "law-1"}, {"iVal": 3}]}],
            }
        ]
    }
    assert retrieval._extract_rows(payload) == [{"doc_slug": "law-1", "display_order": 3}]


def test_merge_ranked_rows_deduplicates_by_doc_section_and_passage() -> None:
    rows = retrieval._merge_ranked_rows(
        [{"doc_slug": "law-1", "section_id": "s1", "passage_id": "p1", "score": 0.5}],
        [{"doc_slug": "law-1", "section_id": "s1", "passage_id": "p1", "score": 0.9}],
        [{"doc_slug": "law-2", "section_id": "s2", "passage_id": "p2", "score": 0.7}],
        top_k=5,
    )
    assert len(rows) == 2
    assert rows[0]["doc_slug"] == "law-2"


def test_tokenize_query_expands_english_legal_terms() -> None:
    tokens = retrieval._tokenize_query("what is bribery punishment in jordanian commercial law")
    assert "رشوة" in tokens
    assert "عقوبة" in tokens
    assert "تجارة" in tokens


@pytest.mark.asyncio
async def test_query_hybrid_context_merges_metadata_semantic_and_keyword(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_metadata(query_text: str, top_k: int = 3):
        assert "التجارة" in query_text
        return [{"doc_slug": "law-meta", "section_id": "", "passage_id": "", "score": 0.4}]

    async def fake_keyword(query_text: str, top_k: int = 4):
        return [{"doc_slug": "law-keyword", "section_id": "s2", "passage_id": "p2", "score": 0.6}]

    async def fake_semantic(query_embedding: list[float], top_k: int = 4):
        assert query_embedding == [0.1, 0.2]
        return [{"doc_slug": "law-semantic", "section_id": "s1", "passage_id": "p1", "score": 0.8}]

    monkeypatch.setattr(retrieval, "query_documents_by_metadata", fake_metadata)
    monkeypatch.setattr(retrieval, "query_passages_by_keyword", fake_keyword)
    monkeypatch.setattr(retrieval, "query_similar_passages_by_embedding", fake_semantic)
    monkeypatch.setattr(retrieval, "_enrich_rows_with_titles_sync", lambda rows: rows)

    rows = await retrieval.query_hybrid_context(query_text="قانون التجارة", query_embedding=[0.1, 0.2], top_k=6)
    assert [row["doc_slug"] for row in rows] == ["law-meta", "law-semantic", "law-keyword"]
