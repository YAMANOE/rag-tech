from __future__ import annotations

from app.nebula.passages import build_passages_for_section, compute_passage_hash


def _section(text: str) -> dict[str, str]:
    return {
        "section_id": "sec-1",
        "version_id": "ver-1",
        "doc_slug": "law-1",
        "section_label": "المادة 1",
        "section_type": "article",
        "section_number": "1",
        "parent_section_id": "",
        "normalized_text": text,
        "original_text": text,
    }


def test_build_passages_returns_single_passage_for_short_section() -> None:
    passages = build_passages_for_section(_section(" ".join(["نص"] * 50)), max_words=220, overlap_words=40)
    assert len(passages) == 1
    assert passages[0]["passage_id"] == "sec-1::p0001"
    assert passages[0]["embedding_status"] == "pending"


def test_build_passages_splits_long_sections_with_overlap() -> None:
    passages = build_passages_for_section(_section(" ".join([f"w{i}" for i in range(500)])), max_words=220, overlap_words=40)
    assert len(passages) == 3
    assert passages[0]["passage_index"] == 1
    assert passages[1]["passage_index"] == 2
    first_tail = passages[0]["normalized_text"].split()[-40:]
    second_head = passages[1]["normalized_text"].split()[:40]
    assert first_tail == second_head


def test_compute_passage_hash_changes_with_text() -> None:
    left = compute_passage_hash(section_id="sec-1", version_id="ver-1", passage_index=1, normalized_text="abc")
    right = compute_passage_hash(section_id="sec-1", version_id="ver-1", passage_index=1, normalized_text="abd")
    assert left != right
