from __future__ import annotations

from app.agent.memory import extract_doc_slugs, summarize_history, update_session_memory


def test_summarize_history_trims_to_latest_items() -> None:
    history = [{"role": "user", "content": f"message-{idx}"} for idx in range(8)]
    result = summarize_history(history, limit=3)
    assert result == [
        {"role": "user", "content": "message-5"},
        {"role": "user", "content": "message-6"},
        {"role": "user", "content": "message-7"},
    ]


def test_summarize_history_skips_empty_content() -> None:
    history = [
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": "   "},
        {"role": "assistant", "content": "second"},
    ]
    assert summarize_history(history) == [
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": "second"},
    ]


def test_summarize_history_truncates_long_content() -> None:
    history = [{"role": "assistant", "content": "x" * 900}]
    result = summarize_history(history)
    assert len(result[0]["content"]) == 500


def test_extract_doc_slugs_deduplicates_in_order() -> None:
    context = [
        {"doc_slug": "law-1966-12"},
        {"target_doc_slug": "law-1972-17"},
        {"doc_slug": "law-1966-12"},
        {"target_doc_slug": "law-2001-4"},
    ]
    assert extract_doc_slugs(context) == ["law-1966-12", "law-1972-17", "law-2001-4"]


def test_update_session_memory_tracks_recent_fields() -> None:
    result = update_session_memory(
        {},
        question="ما هو قانون التجارة؟",
        answer="هو قانون ينظم الأعمال التجارية.",
        retrieved_context=[{"doc_slug": "law-1966-12"}],
    )
    assert result["recent_questions"] == ["ما هو قانون التجارة؟"]
    assert result["recent_answers"] == ["هو قانون ينظم الأعمال التجارية."]
    assert result["recent_doc_slugs"] == ["law-1966-12"]
    assert result["last_question"] == "ما هو قانون التجارة؟"
    assert result["last_retrieval_count"] == 1


def test_update_session_memory_caps_recent_questions() -> None:
    memory = {"recent_questions": [f"q{idx}" for idx in range(5)]}
    result = update_session_memory(memory, question="q5", answer="a", retrieved_context=[])
    assert result["recent_questions"] == ["q1", "q2", "q3", "q4", "q5"]


def test_update_session_memory_caps_recent_answers() -> None:
    memory = {"recent_answers": ["a1", "a2", "a3"]}
    result = update_session_memory(memory, question="q", answer="a4", retrieved_context=[])
    assert result["recent_answers"] == ["a2", "a3", "a4"]


def test_update_session_memory_caps_recent_doc_slugs() -> None:
    memory = {"recent_doc_slugs": [f"law-{idx}" for idx in range(8)]}
    result = update_session_memory(
        memory,
        question="q",
        answer="a",
        retrieved_context=[{"doc_slug": "law-9"}, {"target_doc_slug": "law-10"}],
    )
    assert result["recent_doc_slugs"] == [
        "law-2",
        "law-3",
        "law-4",
        "law-5",
        "law-6",
        "law-7",
        "law-9",
        "law-10",
    ]


def test_update_session_memory_caps_recent_topics() -> None:
    memory = {"recent_topics": [f"topic-{idx}" for idx in range(5)]}
    result = update_session_memory(memory, question="topic-5", answer="answer", retrieved_context=[])
    assert result["recent_topics"] == ["topic-1", "topic-2", "topic-3", "topic-4", "topic-5"]

