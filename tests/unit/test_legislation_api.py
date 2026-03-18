from __future__ import annotations

from types import SimpleNamespace

from fastapi import HTTPException
import pytest

from app.api import legislation


def _request_with_user(user_id: str = "") -> SimpleNamespace:
    return SimpleNamespace(state=SimpleNamespace(auth_user_id=user_id))


@pytest.mark.asyncio
async def test_list_legislation_maps_documents(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_list_all_documents():
        return [{"doc_slug": "law-1", "doc_id": "1", "title_ar": "قانون", "title_en": "Law"}]

    monkeypatch.setattr(legislation, "list_all_documents", fake_list_all_documents)

    payload = await legislation.list_legislation(request=_request_with_user(), db=None)  # type: ignore[arg-type]
    assert payload == [{"doc_slug": "law-1", "doc_id": "1", "title_ar": "قانون", "title_en": "Law"}]


@pytest.mark.asyncio
async def test_get_legislation_detail_includes_full_section_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_get_document_sections(doc_slug: str):
        assert doc_slug == "law-1"
        return {
            "doc_slug": "law-1",
            "doc_id": "1",
            "title_ar": "قانون",
            "title_en": "Law",
            "doc_type": "law",
            "doc_number": "1",
            "issue_year": "2020",
            "publication_date": "2020-01-01",
            "effective_date": "2020-01-02",
            "status_normalized": "active",
            "primary_topic_ar": "تجارة",
            "sections": [
                {
                    "section_id": "s1",
                    "section_label": "المادة 1",
                    "raw_text": "النص الأصلي",
                    "normalized_text": "النص المنظم",
                    "section_type": "article",
                    "section_number": "1",
                    "parent_section_id": "",
                    "display_order": "1",
                    "version_id": "v1",
                }
            ],
        }

    monkeypatch.setattr(legislation, "get_document_sections", fake_get_document_sections)

    payload = await legislation.get_legislation_detail(
        "law-1",
        request=_request_with_user(),
        db=None,  # type: ignore[arg-type]
    )
    assert payload["sections"][0]["raw_text"] == "النص الأصلي"
    assert payload["sections"][0]["display_order"] == "1"
    assert payload["doc_number"] == "1"


@pytest.mark.asyncio
async def test_get_legislation_detail_raises_404_when_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_get_document_sections(doc_slug: str):
        return None

    monkeypatch.setattr(legislation, "get_document_sections", fake_get_document_sections)

    with pytest.raises(HTTPException) as exc:
        await legislation.get_legislation_detail(
            "missing",
            request=_request_with_user(),
            db=None,  # type: ignore[arg-type]
        )
    assert exc.value.status_code == 404
