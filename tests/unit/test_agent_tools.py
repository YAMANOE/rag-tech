from __future__ import annotations

import json

import pytest

from app.agent.tools import graph_traversal, vector_search


@pytest.mark.asyncio
async def test_vector_search_falls_back_to_non_embedding_hybrid_query(monkeypatch: pytest.MonkeyPatch) -> None:
    async def failing_embed(query_text: str):
        raise RuntimeError("disabled")

    async def fake_hybrid(*, query_text: str, query_embedding, top_k: int):
        assert query_text == "قانون التجارة"
        assert query_embedding is None
        assert top_k == 6
        return [
            {
                "source": "metadata_search",
                "doc_slug": "law-1966-12",
                "section_id": "",
                "passage_id": "",
                "section_label": "metadata",
                "normalized_text": "قانون التجارة رقم 12 لسنة 1966",
                "score": 0.7,
            }
        ]

    monkeypatch.setattr("app.agent.tools.embed_query", failing_embed)
    monkeypatch.setattr("app.agent.tools.query_hybrid_context", fake_hybrid)

    payload = await vector_search.ainvoke({"query": "قانون التجارة"})
    rows = json.loads(payload)
    assert rows[0]["doc_slug"] == "law-1966-12"
    assert rows[0]["source"] == "metadata_search"


@pytest.mark.asyncio
async def test_graph_traversal_normalizes_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_neighbors(node_ref: str, max_hops: int = 2):
        assert node_ref == "law-1966-12"
        assert max_hops == 2
        return [{"source_id": "1", "edge_type": "AMENDS", "target_id": "2", "target_doc_slug": "law-1972-17"}]

    monkeypatch.setattr("app.agent.tools.query_legal_graph_neighbors", fake_neighbors)

    payload = await graph_traversal.ainvoke({"node_ref": "law-1966-12"})
    rows = json.loads(payload)
    assert rows == [
        {
            "source": "graph_traversal",
            "source_id": "1",
            "edge_type": "AMENDS",
            "target_id": "2",
            "target_doc_slug": "law-1972-17",
            "target_title_ar": "",
            "target_section_label": "",
        }
    ]
