from __future__ import annotations

from typing import Any

import pytest

from app.agent.pipeline import LegalAssistantAgent
from app.agent.schemas import InputAssessment, RetrievalAssessment


async def _collect_events(stream) -> list[dict[str, Any]]:
    return [event async for event in stream]


def _retrieval(*items: dict[str, Any]) -> RetrievalAssessment:
    doc_slugs: list[str] = []
    for item in items:
        doc_slug = str(item.get("doc_slug", "") or item.get("target_doc_slug", "")).strip()
        if doc_slug and doc_slug not in doc_slugs:
            doc_slugs.append(doc_slug)
    return RetrievalAssessment(
        items=list(items),
        doc_slugs=doc_slugs,
        coverage_score=0.8 if items else 0.0,
        evidence_score=0.9 if items else 0.0,
    )


def test_parse_tool_payload_from_json_string() -> None:
    payload = '[{"doc_slug":"law-1966-12"},{"doc_slug":"law-1972-17"}]'
    assert LegalAssistantAgent._parse_tool_payload(payload) == [
        {"doc_slug": "law-1966-12"},
        {"doc_slug": "law-1972-17"},
    ]


@pytest.mark.parametrize("payload", ["not-json", "{}", "[]", 123])
def test_parse_tool_payload_handles_invalid_shapes(payload: object) -> None:
    assert LegalAssistantAgent._parse_tool_payload(payload) == []


def test_rank_context_deduplicates_and_orders_results() -> None:
    agent = LegalAssistantAgent()
    retrieval = agent._rank_context(
        "قانون التجارة",
        [
            {"source": "vector_search", "doc_slug": "law-1966-12", "normalized_text": "قانون التجارة"},
            {"source": "graph_traversal", "doc_slug": "law-1966-12", "edge_type": "AMENDS"},
            {"source": "vector_search", "doc_slug": "law-1966-12", "normalized_text": "قانون التجارة"},
        ],
    )
    assert retrieval.doc_slugs == ["law-1966-12"]
    assert len(retrieval.items) == 2
    assert retrieval.coverage_score > 0


def test_fallback_synthesis_returns_insufficient_context_when_empty() -> None:
    assert "قاعدة المعرفة" in LegalAssistantAgent._fallback_synthesis(RetrievalAssessment())


def test_fallback_synthesis_summarizes_sections_and_edges() -> None:
    answer = LegalAssistantAgent._fallback_synthesis(
        _retrieval(
            {"doc_slug": "law-1966-12", "section_label": "المادة 1", "normalized_text": "نص قانوني مختصر"},
            {"source": "graph_traversal", "edge_type": "AMENDS", "target_doc_slug": "law-1972-17"},
        )
    )
    assert "[law-1966-12]" in answer
    assert "AMENDS" in answer


def test_finalize_answer_direct_response() -> None:
    agent = LegalAssistantAgent()
    final_answer, status, notes = agent._finalize_answer(
        answer="مرحباً بك",
        retrieval=RetrievalAssessment(),
        input_assessment=InputAssessment(
            intent="greeting",
            domain_score=0.2,
            should_retrieve=False,
            direct_response="مرحباً بك",
        ),
    )
    assert final_answer == "مرحباً بك"
    assert status == "direct_response"
    assert notes == ["Answered directly without retrieval."]


def test_finalize_answer_when_no_retrieval_returns_insufficient_context() -> None:
    agent = LegalAssistantAgent()
    final_answer, status, notes = agent._finalize_answer(
        answer="",
        retrieval=RetrievalAssessment(),
        input_assessment=InputAssessment(intent="legal_query", domain_score=0.9, should_retrieve=True),
    )
    assert "قاعدة المعرفة" in final_answer
    assert status == "insufficient_context"
    assert notes == ["No grounded retrieval evidence found."]


def test_yield_blocks_splits_long_text() -> None:
    blocks = LegalAssistantAgent._yield_blocks("x" * 250, block_size=100)
    assert [len(block) for block in blocks] == [100, 100, 50]


@pytest.mark.asyncio
async def test_run_handles_greeting_without_retrieval() -> None:
    agent = LegalAssistantAgent()
    result = await agent.run("مرحبا", [], "user-1", "session-1")
    assert result["sources"] == []
    assert result["guardrails"]["input"]["intent"] == "greeting"
    assert result["guardrails"]["output_status"] == "direct_response"
    assert "RegTech" in result["reply"]


@pytest.mark.asyncio
async def test_run_returns_grounded_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    agent = LegalAssistantAgent()
    retrieval = _retrieval(
        {"doc_slug": "law-1966-12", "section_label": "المادة 1", "normalized_text": "التجارة تنظم الأعمال"},
    )

    async def fake_retrieve(message: str) -> RetrievalAssessment:
        assert "التجارة" in message
        return retrieval

    async def fake_invoke(prompt: str) -> str:
        assert "law-1966-12" in prompt
        return "قانون التجارة ينظم الأعمال التجارية داخل المملكة."

    monkeypatch.setattr(agent, "_retrieve_context", fake_retrieve)
    monkeypatch.setattr(agent, "_invoke_with_fallback", fake_invoke)

    result = await agent.run("ما هو موضوع قانون التجارة؟", [], "user-1", "session-1")
    assert result["sources"] == ["law-1966-12"]
    assert result["guardrails"]["output_status"] == "grounded"
    assert result["memory_update"]["recent_doc_slugs"] == ["law-1966-12"]
    assert "law-1966-12" in result["reply"]


@pytest.mark.asyncio
async def test_run_falls_back_when_llm_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    agent = LegalAssistantAgent()
    retrieval = _retrieval(
        {"doc_slug": "law-1966-12", "section_label": "المادة 2", "normalized_text": "نص قانوني قصير"},
    )

    async def fake_retrieve(message: str) -> RetrievalAssessment:
        return retrieval

    async def failing_invoke(prompt: str) -> str:
        raise RuntimeError("quota")

    monkeypatch.setattr(agent, "_retrieve_context", fake_retrieve)
    monkeypatch.setattr(agent, "_invoke_with_fallback", failing_invoke)

    result = await agent.run("اشرح هذا القانون", [], "user-1", "session-1")
    assert result["guardrails"]["output_status"] == "grounded"
    assert ("استناداً إلى ما توفر" in result["reply"]) or ("خلاصة مستندة" in result["reply"])


@pytest.mark.asyncio
async def test_stream_greeting_emits_statuses_and_done() -> None:
    agent = LegalAssistantAgent()
    events = await _collect_events(agent.stream("مرحبا", [], "user-1", "session-1"))
    assert events[0]["stage"] == "started"
    assert events[1]["stage"] == "guardrails"
    assert any(event["type"] == "delta" for event in events)
    assert events[-1]["type"] == "done"
    assert events[-1]["guardrails"]["output_status"] == "direct_response"


@pytest.mark.asyncio
async def test_stream_returns_insufficient_context_when_retrieval_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    agent = LegalAssistantAgent()

    async def fake_retrieve(message: str) -> RetrievalAssessment:
        return RetrievalAssessment()

    monkeypatch.setattr(agent, "_retrieve_context", fake_retrieve)

    events = await _collect_events(agent.stream("ما هو موضوع هذا القانون؟", [], "user-1", "session-1"))
    assert any(event.get("stage") == "retrieving" for event in events if event["type"] == "status")
    assert events[-1]["type"] == "done"
    assert events[-1]["guardrails"]["output_status"] == "insufficient_context"


@pytest.mark.asyncio
async def test_stream_emits_llm_chunks_and_done(monkeypatch: pytest.MonkeyPatch) -> None:
    agent = LegalAssistantAgent()
    retrieval = _retrieval(
        {"doc_slug": "law-1966-12", "section_label": "المادة 1", "normalized_text": "نص قانوني"},
    )

    async def fake_retrieve(message: str) -> RetrievalAssessment:
        return retrieval

    async def fake_astream(prompt: str):
        yield "قانون التجارة "
        yield "ينظم الأعمال."

    monkeypatch.setattr(agent, "_retrieve_context", fake_retrieve)
    monkeypatch.setattr(agent, "_astream_llm", fake_astream)

    events = await _collect_events(agent.stream("اشرح قانون التجارة", [], "user-1", "session-1"))
    deltas = [event["delta"] for event in events if event["type"] == "delta"]
    assert "".join(deltas).startswith("قانون التجارة ينظم الأعمال.")
    assert any(event.get("stage") == "generating" for event in events if event["type"] == "status")
    assert events[-1]["type"] == "done"
    assert events[-1]["sources"] == ["law-1966-12"]


@pytest.mark.asyncio
async def test_stream_falls_back_to_block_stream_when_llm_stream_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    agent = LegalAssistantAgent()
    retrieval = _retrieval(
        {"doc_slug": "law-1966-12", "section_label": "المادة 3", "normalized_text": "نص قانوني طويل نسبياً"},
    )

    async def fake_retrieve(message: str) -> RetrievalAssessment:
        return retrieval

    async def failing_astream(prompt: str):
        if False:
            yield ""
        raise RuntimeError("stream failed")

    async def fake_invoke(prompt: str) -> str:
        return "هذه إجابة بديلة مبنية على السياق المسترجع."

    monkeypatch.setattr(agent, "_retrieve_context", fake_retrieve)
    monkeypatch.setattr(agent, "_astream_llm", failing_astream)
    monkeypatch.setattr(agent, "_invoke_with_fallback", fake_invoke)

    events = await _collect_events(agent.stream("اشرح هذا القانون", [], "user-1", "session-1"))
    assert any(event["type"] == "delta" for event in events)
    assert events[-1]["type"] == "done"
    assert events[-1]["guardrails"]["output_status"] == "grounded"
