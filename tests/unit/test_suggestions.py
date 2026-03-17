from __future__ import annotations

from app.agent.suggestions import build_suggestions


def test_build_suggestions_with_primary_doc_adds_summary_and_full_text() -> None:
    result = build_suggestions(
        question="ما هو موضوع هذا القانون؟",
        answer="جواب",
        retrieved_context=[{"doc_slug": "law-1966-12", "title_ar": "قانون التجارة"}],
    )
    kinds = [item.kind for item in result]
    assert "summary" in kinds
    assert "full_text" in kinds


def test_build_suggestions_without_context_keeps_follow_up_actions() -> None:
    result = build_suggestions(question="مرحبا", answer="جواب", retrieved_context=[])
    kinds = [item.kind for item in result]
    assert "follow_up" in kinds
    assert "conflict_check" in kinds


def test_build_suggestions_skips_conflict_check_for_conflict_question() -> None:
    result = build_suggestions(
        question="هل يوجد تعارض بين القانونين؟",
        answer="جواب",
        retrieved_context=[{"doc_slug": "law-1966-12"}],
    )
    assert all(item.kind != "conflict_check" for item in result)


def test_build_suggestions_carries_doc_slug_and_title() -> None:
    result = build_suggestions(
        question="اشرح القانون",
        answer="جواب",
        retrieved_context=[{"doc_slug": "law-1966-12", "title_ar": "قانون التجارة"}],
    )
    summary = next(item for item in result if item.kind == "summary")
    assert summary.doc_slug == "law-1966-12"
    assert summary.title_ar == "قانون التجارة"


def test_build_suggestions_limits_total_items_to_four() -> None:
    result = build_suggestions(
        question="اشرح هذا القانون",
        answer="جواب",
        retrieved_context=[{"doc_slug": "law-1966-12", "title_ar": "قانون التجارة"}],
    )
    assert len(result) == 4

