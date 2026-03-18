from app.legal_intelligence.legislation_search import search_legislation_documents


def _docs() -> list[dict]:
    return [
        {
            "doc_slug": "law-2025-13",
            "doc_id": "d1",
            "title_ar": "قانون التعاونيات",
            "title_en": "Cooperatives Law",
        },
        {
            "doc_slug": "reg-2011-27",
            "doc_id": "d2",
            "title_ar": "نظام التنظيم الاداري لدائرة الجمارك",
            "title_en": "Customs Administration Regulation",
        },
    ]


def test_search_exact_identifier_ranked_first() -> None:
    matches = search_legislation_documents(docs=_docs(), query="law-2025-13", limit=10)
    assert matches
    assert matches[0].doc_slug == "law-2025-13"
    assert matches[0].match_type == "exact_identifier"


def test_search_exact_title_and_partial_title() -> None:
    exact = search_legislation_documents(docs=_docs(), query="قانون التعاونيات", limit=10)
    assert exact
    assert exact[0].doc_slug == "law-2025-13"
    assert exact[0].match_type in {"exact_title", "prefix_title"}

    partial = search_legislation_documents(docs=_docs(), query="التعاونيات", limit=10)
    assert partial
    assert partial[0].doc_slug == "law-2025-13"
    assert partial[0].match_type == "partial_title"

