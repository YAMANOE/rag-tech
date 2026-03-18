from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


_ARABIC_CHAR_NORMALIZATION = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ى": "ي",
        "ؤ": "و",
        "ئ": "ي",
        "ة": "ه",
        "ـ": "",
    }
)

_DIACRITICS_RE = re.compile(r"[\u064b-\u065f\u0670]")
_NON_TEXT_RE = re.compile(r"[^\w\u0600-\u06ff]+", flags=re.UNICODE)
_SPACES_RE = re.compile(r"\s+")


def normalize_legal_text(value: str) -> str:
    text = (value or "").strip().lower().translate(_ARABIC_CHAR_NORMALIZATION)
    text = _DIACRITICS_RE.sub("", text)
    text = _NON_TEXT_RE.sub(" ", text)
    return _SPACES_RE.sub(" ", text).strip()


def _compact(value: str) -> str:
    return normalize_legal_text(value).replace(" ", "")


@dataclass(slots=True)
class SearchMatch:
    doc_slug: str
    doc_id: str
    title_ar: str
    title_en: str
    score: int
    match_type: str


def _score_match(query: str, doc_slug: str, title_ar: str, title_en: str) -> tuple[int, str] | None:
    q = normalize_legal_text(query)
    if not q:
        return None

    slug = normalize_legal_text(doc_slug)
    ar = normalize_legal_text(title_ar)
    en = normalize_legal_text(title_en)
    titles = [text for text in (ar, en) if text]

    if q == slug:
        return 1000, "exact_identifier"
    if slug.startswith(q):
        return 760, "prefix_identifier"
    if q in slug:
        return 680, "partial_identifier"

    for title in titles:
        if q == title:
            return 900, "exact_title"

    for title in titles:
        if title.startswith(q):
            return 820, "prefix_title"

    q_compact = _compact(q)
    for title in titles:
        if q in title or (q_compact and q_compact in _compact(title)):
            return 700, "partial_title"
    return None


def search_legislation_documents(
    *,
    docs: list[dict[str, Any]],
    query: str,
    limit: int = 20,
) -> list[SearchMatch]:
    matches: list[SearchMatch] = []
    for doc in docs:
        doc_slug = str(doc.get("doc_slug", "")).strip()
        title_ar = str(doc.get("title_ar", "")).strip()
        title_en = str(doc.get("title_en", "")).strip()
        if not doc_slug:
            continue
        scored = _score_match(query, doc_slug, title_ar, title_en)
        if scored is None:
            continue
        score, match_type = scored
        matches.append(
            SearchMatch(
                doc_slug=doc_slug,
                doc_id=str(doc.get("doc_id", "")).strip(),
                title_ar=title_ar,
                title_en=title_en,
                score=score,
                match_type=match_type,
            )
        )

    matches.sort(
        key=lambda row: (
            row.score,
            -len(normalize_legal_text(row.title_ar or row.title_en or row.doc_slug)),
            row.doc_slug,
        ),
        reverse=True,
    )
    return matches[: max(1, min(100, int(limit)))]

