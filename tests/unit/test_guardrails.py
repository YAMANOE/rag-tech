from __future__ import annotations

import pytest

from app.agent.guardrails import (
    append_grounding_footer,
    assess_user_input,
    build_greeting_response,
    build_insufficient_context_response,
    build_off_topic_response,
    clamp_conflict_count,
    ensure_medium_answer,
    has_legal_signal,
    has_recent_legal_context,
    is_follow_up,
    is_greeting,
    normalize_text,
    tokenize,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (" مرحبا ", "مرحبا"),
        ("الســلامُ عليكم", "السلام عليكم"),
        ("Law   Article 14", "law article 14"),
    ],
)
def test_normalize_text(value: str, expected: str) -> None:
    assert normalize_text(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("مرحبا كيف حالك", ["مرحبا", "كيف", "حالك"]),
        ("What is Article 14?", ["what", "is", "article", "14"]),
        ("", []),
    ],
)
def test_tokenize(value: str, expected: list[str]) -> None:
    assert tokenize(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "مرحبا",
        "السلام عليكم",
        "hello",
        "good morning",
    ],
)
def test_is_greeting_true(value: str) -> None:
    assert is_greeting(value) is True


@pytest.mark.parametrize(
    "value",
    [
        "ما هو موضوع قانون التجارة؟",
        "اشرح المادة 14",
        "temperature today",
    ],
)
def test_is_greeting_false(value: str) -> None:
    assert is_greeting(value) is False


@pytest.mark.parametrize(
    "value",
    [
        "ما هو قانون التجارة؟",
        "اشرح المادة 14",
        "legal basis of this regulation",
        "هل يوجد تعارض بين القانونين؟",
    ],
)
def test_has_legal_signal_true(value: str) -> None:
    assert has_legal_signal(value) is True


@pytest.mark.parametrize(
    "value",
    [
        "what is the weather today",
        "best movie this week",
        "travel guide to aqaba",
    ],
)
def test_has_legal_signal_false(value: str) -> None:
    assert has_legal_signal(value) is False


@pytest.mark.parametrize(
    "value",
    [
        "لخّص هذا القانون",
        "اعطني النص الكامل",
        "what about this one",
        "summary please",
    ],
)
def test_is_follow_up_true(value: str) -> None:
    assert is_follow_up(value) is True


@pytest.mark.parametrize(
    "value",
    [
        "ما هو قانون التجارة؟",
        "طقس عمان",
        "hello",
    ],
)
def test_is_follow_up_false(value: str) -> None:
    assert is_follow_up(value) is False


def test_has_recent_legal_context_from_history() -> None:
    history = [{"role": "assistant", "content": "قانون التجارة رقم 12 لسنة 1966"}]
    assert has_recent_legal_context(history) is True


def test_has_recent_legal_context_from_memory() -> None:
    assert has_recent_legal_context([], {"recent_doc_slugs": ["law-1966-12"]}) is True


def test_has_recent_legal_context_false() -> None:
    assert has_recent_legal_context([], {}) is False


def test_assess_user_input_greeting() -> None:
    result = assess_user_input("مرحبا", [], {})
    assert result.intent == "greeting"
    assert result.should_retrieve is False
    assert "RegTech" in str(result.direct_response)


def test_assess_user_input_off_topic() -> None:
    result = assess_user_input("ما هو طقس عمان اليوم؟", [], {})
    assert result.intent == "off_topic"
    assert result.should_retrieve is False
    assert "التشريعات الأردنية" in str(result.direct_response)


def test_assess_user_input_follow_up_from_memory() -> None:
    result = assess_user_input("اشرح أكثر", [], {"recent_doc_slugs": ["law-1966-12"]})
    assert result.intent == "follow_up"
    assert result.should_retrieve is True


def test_assess_user_input_legal_query() -> None:
    result = assess_user_input("ما هو موضوع قانون التجارة؟", [], {})
    assert result.intent == "legal_query"
    assert result.should_retrieve is True
    assert result.direct_response is None


def test_build_greeting_response_mentions_capabilities() -> None:
    response = build_greeting_response()
    assert "المواد" in response
    assert "RegTech" in response


def test_build_off_topic_response_mentions_scope() -> None:
    response = build_off_topic_response()
    assert "التشريعات الأردنية" in response
    assert "قانون" in response


def test_build_insufficient_context_response_is_polite() -> None:
    response = build_insufficient_context_response()
    assert "قاعدة المعرفة" in response
    assert "اسم التشريع" in response


def test_ensure_medium_answer_keeps_short_text() -> None:
    value = "هذه إجابة قصيرة ومباشرة."
    assert ensure_medium_answer(value) == value


def test_ensure_medium_answer_trims_long_text() -> None:
    value = " ".join(["فقرة"] * 700)
    assert len(ensure_medium_answer(value)) <= 1500


def test_append_grounding_footer_prefers_law_names() -> None:
    answer = "هذا ملخص موجز."
    context = [
        {"doc_slug": "law-1966-12", "title_ar": "قانون التجارة"},
        {"target_doc_slug": "law-1972-17", "target_title_ar": "قانون الشركات"},
    ]
    result = append_grounding_footer(answer, context)
    assert "قانون التجارة" in result
    assert "قانون الشركات" in result


def test_append_grounding_footer_falls_back_to_slug() -> None:
    answer = "هذا ملخص موجز."
    context = [{"doc_slug": "law-1966-12"}]
    result = append_grounding_footer(answer, context)
    assert "law-1966-12" in result


def test_append_grounding_footer_skips_when_already_grounded() -> None:
    answer = "هذا الجواب.\n\nالاستناد الرئيس: [law-1966-12]"
    context = [{"doc_slug": "law-1972-17"}]
    assert append_grounding_footer(answer, context) == answer


@pytest.mark.parametrize(
    ("value", "expected"),
    [(-4, 0), (0, 0), (4, 4), (10, 10), (17, 10)],
)
def test_clamp_conflict_count(value: int, expected: int) -> None:
    assert clamp_conflict_count(value) == expected
