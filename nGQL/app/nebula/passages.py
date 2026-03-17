from __future__ import annotations

import hashlib
import re
from typing import Any


def _tokenize_words(value: str) -> list[str]:
    return [token for token in re.split(r"\s+", value.strip()) if token]


def _slice_words(tokens: list[str], start: int, end: int) -> str:
    return " ".join(tokens[start:end]).strip()


def compute_passage_hash(
    *,
    section_id: str,
    version_id: str,
    passage_index: int,
    normalized_text: str,
) -> str:
    payload = f"{section_id}|{version_id}|{passage_index}|{normalized_text.strip()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_passages_for_section(
    section: dict[str, Any],
    *,
    max_words: int,
    overlap_words: int,
) -> list[dict[str, Any]]:
    section_id = str(section.get("section_id", "")).strip()
    version_id = str(section.get("version_id", "")).strip()
    doc_slug = str(section.get("doc_slug", "")).strip()
    section_label = str(section.get("section_label", "")).strip()
    section_type = str(section.get("section_type", "")).strip()
    section_number = str(section.get("section_number", "")).strip()
    parent_section_id = str(section.get("parent_section_id", "")).strip()
    normalized_text = str(section.get("normalized_text", "")).strip()
    raw_text = str(section.get("original_text", "") or section.get("raw_text", "")).strip()

    if not section_id or not version_id or not normalized_text:
        return []

    normalized_tokens = _tokenize_words(normalized_text)
    raw_tokens = _tokenize_words(raw_text) if raw_text else normalized_tokens
    if not normalized_tokens:
        return []

    window = max(1, max_words)
    overlap = min(max(0, overlap_words), max(0, window - 1))
    step = max(1, window - overlap)

    passages: list[dict[str, Any]] = []
    for passage_index, start in enumerate(range(0, len(normalized_tokens), step), start=1):
        end = min(len(normalized_tokens), start + window)
        norm_chunk = _slice_words(normalized_tokens, start, end)
        raw_end = min(len(raw_tokens), end)
        raw_chunk = _slice_words(raw_tokens, start, raw_end) if raw_tokens else norm_chunk
        if not norm_chunk:
            continue

        passage_id = f"{section_id}::p{passage_index:04d}"
        passages.append(
            {
                "passage_id": passage_id,
                "section_id": section_id,
                "doc_slug": doc_slug,
                "version_id": version_id,
                "section_label": section_label,
                "section_type": section_type,
                "section_number": section_number,
                "parent_section_id": parent_section_id,
                "passage_index": passage_index,
                "normalized_text": norm_chunk,
                "raw_text": raw_chunk or norm_chunk,
                "content_hash": compute_passage_hash(
                    section_id=section_id,
                    version_id=version_id,
                    passage_index=passage_index,
                    normalized_text=norm_chunk,
                ),
                "embedding_status": "pending",
            }
        )

        if end >= len(normalized_tokens):
            break

    return passages
