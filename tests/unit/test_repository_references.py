from __future__ import annotations

from app.db import repository


def test_normalize_reference_item_maps_core_fields() -> None:
    raw = {
        "doc_slug": "law-1966-12",
        "title_ar": "قانون التجارة",
        "title_en": "Trade Law",
        "section_label": "المادة 1",
        "raw_text": "نص المادة 1",
        "passage_id": "passage-1",
    }
    item = repository._normalize_reference_item(raw, 0)
    assert item["id"] == "passage-1"
    assert item["docSlug"] == "law-1966-12"
    assert item["titleAr"] == "قانون التجارة"
    assert item["sectionLabel"] == "المادة 1"
    assert item["excerpt"] == "نص المادة 1"


def test_normalize_reference_item_uses_fallback_id_when_missing() -> None:
    raw = {
        "doc_slug": "law-1972-17",
        "normalized_text": "ملخص",
    }
    item = repository._normalize_reference_item(raw, 3)
    assert item["id"] == "law-1972-17"
    assert item["docSlug"] == "law-1972-17"
    assert item["excerpt"] == "ملخص"


def test_normalize_reference_list_skips_non_dict_items() -> None:
    items = repository._normalize_reference_list(
        [
            {"doc_slug": "law-1", "raw_text": "text"},
            "bad",  # type: ignore[list-item]
            10,  # type: ignore[list-item]
        ]
    )
    assert len(items) == 1
    assert items[0]["docSlug"] == "law-1"
