from __future__ import annotations

import pytest

from app.legal_intelligence import obligations


@pytest.mark.asyncio
async def test_extract_obligations_pilot_detects_obligation(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_list_docs():
        return [
            {
                "doc_slug": "law-1",
                "doc_type": "law",
                "title_ar": "قانون التجارة",
                "primary_topic_ar": "تجاري",
                "primary_topic": "commercial",
            }
        ]

    async def fake_detail(_doc_slug: str):
        return {
            "sections": [
                {
                    "section_id": "s1",
                    "raw_text": "يجب على التاجر تقديم المستندات خلال 30 يوم وإلا يعاقب بغرامة.",
                }
            ]
        }

    monkeypatch.setattr(obligations, "list_all_documents", fake_list_docs)
    monkeypatch.setattr(obligations, "get_document_sections", fake_detail)

    payload = await obligations.extract_obligations_pilot(max_documents=1)
    assert payload["obligations_found"] == 1
    item = payload["obligations"][0]
    assert item["doc_slug"] == "law-1"
    assert item["deadline_text"] is not None
    assert item["penalty_text"] is not None

