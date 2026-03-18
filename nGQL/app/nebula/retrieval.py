from __future__ import annotations

import asyncio
import json
import math
import re
import threading
import time
from contextlib import suppress
from typing import Any

from nebula3.Config import Config
from nebula3.gclient.net import ConnectionPool

from app.core.config import settings


_ARABIC_STOPWORDS = {
    "في", "من", "على", "الى", "إلى", "عن", "ما", "ماذا", "هل", "هذا", "هذه", "ذلك", "تلك",
    "هو", "هي", "و", "أو", "ثم", "كما", "مع", "بعد", "قبل", "ضمن", "حسب", "بموجب", "رقم",
    "لسنة", "القانون", "قانون", "النظام", "نظام", "الاساس", "الأساس", "القانوني",
    "المادة", "مادة", "المواد", "مواد",
}
_EN_STOPWORDS = {
    "the", "a", "an", "what", "is", "are", "of", "in", "on", "for", "to", "and", "or", "today",
    "weather", "legal", "basis", "law",
}

_EN_ARABIC_LEGAL_HINTS = {
    "bribery": "رشوة",
    "bribe": "رشوة",
    "penalty": "عقوبة",
    "punishment": "عقوبة",
    "commercial": "تجارة",
    "trade": "تجارة",
    "law": "قانون",
    "article": "مادة",
    "constitution": "دستور",
    "criminal": "جنائي",
    "crime": "جريمة",
    "amendment": "تعديل",
    "draft": "مسودة",
}

_DOC_TYPE_HINTS: dict[str, tuple[str, ...]] = {
    "قانون": ("law", "قانون"),
    "نظام": ("regulation", "نظام"),
    "تعليمات": ("instruction", "تعليمات"),
    "اتفاق": ("agreement", "اتفاق"),
    "معاهدة": ("treaty", "معاهدة"),
}

_pool_singleton: ConnectionPool | None = None
_pool_lock = threading.Lock()


def _normalize_text(value: str) -> str:
    text = value.lower()
    text = text.replace("\u0640", "")
    text = re.sub(r"[؟،؛]", " ", text)
    text = re.sub(r"[\u064b-\u065f]", "", text)
    text = re.sub(r"[^\w\s\u0621-\u063A\u0641-\u064A]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _escape_nql(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _extract_query_hints(query_text: str) -> dict[str, str]:
    normalized = _normalize_text(query_text)
    hints = {
        "normalized_query": normalized,
        "doc_number": "",
        "issue_year": "",
        "title_hint": "",
    }

    year_match = re.search(r"\b(19|20)\d{2}\b", normalized)
    if year_match:
        hints["issue_year"] = year_match.group(0)

    number_match = re.search(r"(?:رقم|number|no)\s*(\d{1,4})\b", normalized)
    if not number_match:
        slug_like = re.search(r"(?:law|regulation|agreement|instruction)-\d{4}-(\d{1,4})\b", normalized)
        if slug_like:
            number_match = slug_like
    if number_match:
        hints["doc_number"] = number_match.group(1)

    for marker in ("قانون", "نظام", "تعليمات", "اتفاقية", "اتفاق", "معاهدة"):
        marker_normalized = _normalize_text(marker)
        if marker_normalized and marker_normalized in normalized:
            trailing = normalized.split(marker_normalized, 1)[1].strip()
            trailing = re.split(r"\b(?:رقم|number|no|لسنة)\b", trailing, maxsplit=1)[0].strip()
            if trailing:
                hints["title_hint"] = trailing
            break

    return hints


def _tokenize_query(query_text: str, *, include_numeric: bool = True) -> list[str]:
    normalized = _normalize_text(query_text)
    tokens = [token for token in normalized.split(" ") if len(token) >= 2]
    expanded_tokens = list(tokens)
    for token in tokens:
        hint = _EN_ARABIC_LEGAL_HINTS.get(token)
        if hint:
            expanded_tokens.extend(_normalize_text(hint).split(" "))

    filtered: list[str] = []
    for token in expanded_tokens:
        if not include_numeric and token.isdigit():
            continue
        if token in _ARABIC_STOPWORDS or token in _EN_STOPWORDS:
            continue
        if token not in filtered:
            filtered.append(token)
    if filtered:
        return filtered
    fallback = expanded_tokens[:6]
    if include_numeric:
        return fallback
    return [token for token in fallback if not token.isdigit()]


def _connect_pool() -> ConnectionPool:
    global _pool_singleton

    if _pool_singleton is not None:
        return _pool_singleton

    with _pool_lock:
        if _pool_singleton is not None:
            return _pool_singleton

        cfg = Config()
        cfg.max_connection_pool_size = 256

        pool = ConnectionPool()
        ok = pool.init([(settings.nebula_host, settings.nebula_port)], cfg)
        if not ok:
            raise RuntimeError("Failed to initialize Nebula connection pool.")

        _pool_singleton = pool

    return _pool_singleton


def _open_session(pool: ConnectionPool):
    credentials = [
        (settings.nebula_user, settings.nebula_password),
        ("root", "nebula"),
        ("root", "password"),
    ]
    last_error: Exception | None = None
    for attempt in range(5):
        for username, password in credentials:
            try:
                session = pool.get_session(username, password)
                if session is not None:
                    return session
            except Exception as exc:
                last_error = exc
                continue

        message = str(last_error).lower() if last_error else ""
        if "no available connection" in message or "pool is closed" in message:
            time.sleep(min(0.2 * (2 ** attempt), 2.0))
            continue
        break
    raise RuntimeError("Unable to authenticate to NebulaGraph with configured credentials.")


def _coerce_value(value_obj: Any) -> Any:
    if not isinstance(value_obj, dict):
        return value_obj

    scalar_keys = ("sVal", "iVal", "fVal", "bVal", "nVal", "uVal", "lVal", "value")
    for key in scalar_keys:
        if key in value_obj:
            return value_obj[key]
    return value_obj


def _extract_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    results = payload.get("results", [])
    if not isinstance(results, list):
        return rows

    for result in results:
        if not isinstance(result, dict):
            continue

        columns = result.get("columns", [])
        if not isinstance(columns, list):
            columns = []

        data_rows = result.get("data", [])
        if not isinstance(data_rows, list):
            continue

        for item in data_rows:
            if not isinstance(item, dict):
                continue
            values = item.get("row", [])
            if not isinstance(values, list):
                continue

            row_dict: dict[str, Any] = {}
            for idx, col in enumerate(columns):
                if idx >= len(values) or not isinstance(col, str):
                    continue
                row_dict[col] = _coerce_value(values[idx])
            if row_dict:
                rows.append(row_dict)

    return rows


def _run_query_rows(session, query: str) -> list[dict[str, Any]]:
    raw = session.execute_json(query)
    return _extract_rows(json.loads(raw))


def _parse_embedding(embedding_value: Any) -> list[float] | None:
    if not isinstance(embedding_value, str) or not embedding_value.strip():
        return None
    try:
        payload = json.loads(embedding_value)
    except Exception:
        return None
    if not isinstance(payload, list):
        return None
    try:
        return [float(value) for value in payload]
    except Exception:
        return None


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or not left:
        return -1.0
    dot = 0.0
    left_norm = 0.0
    right_norm = 0.0
    for idx, left_value in enumerate(left):
        right_value = right[idx]
        dot += left_value * right_value
        left_norm += left_value * left_value
        right_norm += right_value * right_value
    if left_norm <= 0.0 or right_norm <= 0.0:
        return -1.0
    return dot / (math.sqrt(left_norm) * math.sqrt(right_norm))


def _merge_ranked_rows(*groups: list[dict[str, Any]], top_k: int) -> list[dict[str, Any]]:
    ranked: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for group in groups:
        for row in group:
            key = (
                str(row.get("doc_slug", "")),
                str(row.get("section_id", "")),
                str(row.get("passage_id", "")),
            )
            if key in seen:
                continue
            seen.add(key)
            ranked.append(row)
    ranked.sort(key=lambda item: float(item.get("score", 0.0)), reverse=True)
    return ranked[:top_k]


def _run_document_titles_lookup_sync(doc_slugs: list[str]) -> dict[str, dict[str, str]]:
    normalized_slugs = [slug.strip() for slug in doc_slugs if slug and slug.strip()]
    if not normalized_slugs:
        return {}

    literals = ", ".join(f'"{_escape_nql(slug)}"' for slug in normalized_slugs)
    query = f"""
    USE {settings.nebula_space};
    MATCH (d:Document)
    WHERE d.Document.doc_slug IN [{literals}]
    RETURN
      d.Document.doc_slug AS doc_slug,
      d.Document.title_ar AS title_ar,
      d.Document.title_en AS title_en;
    """

    pool = _connect_pool()
    session = _open_session(pool)
    try:
        rows = _run_query_rows(session, query)
    except Exception:
        return {}
    finally:
        with suppress(Exception):
            session.release()

    title_map: dict[str, dict[str, str]] = {}
    for row in rows:
        slug = str(row.get("doc_slug", "")).strip()
        if not slug:
            continue
        title_map[slug] = {
            "title_ar": str(row.get("title_ar", "")).strip(),
            "title_en": str(row.get("title_en", "")).strip(),
        }
    return title_map


def _enrich_rows_with_titles_sync(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    doc_slugs: list[str] = []
    for row in rows:
        slug = str(row.get("doc_slug", "")).strip()
        if slug and slug not in doc_slugs:
            doc_slugs.append(slug)
        if len(doc_slugs) >= 24:
            break

    title_map = _run_document_titles_lookup_sync(doc_slugs)
    if not title_map:
        return rows

    enriched: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        slug = str(item.get("doc_slug", "")).strip()
        mapped = title_map.get(slug, {})
        if not str(item.get("title_ar", "")).strip():
            item["title_ar"] = mapped.get("title_ar", "")
        if not str(item.get("title_en", "")).strip():
            item["title_en"] = mapped.get("title_en", "")
        enriched.append(item)
    return enriched


def _run_passage_vector_query_sync(query_embedding: list[float], top_k: int) -> list[dict[str, Any]]:
    embedding_literal = ",".join(f"{value:.8f}" for value in query_embedding)
    vector_query_with_index = f"""
    USE {settings.nebula_space};
    LOOKUP ON Passage
    YIELD
      Passage.doc_slug AS doc_slug,
      Passage.section_id AS section_id,
      Passage.passage_id AS passage_id,
      Passage.section_label AS section_label,
      Passage.section_type AS section_type,
      Passage.section_number AS section_number,
      Passage.raw_text AS raw_text,
      Passage.normalized_text AS normalized_text
    USING INDEX passage_embedding_index
    ORDER BY vector_distance(Passage.embedding, [{embedding_literal}], "cosine") ASC
    LIMIT {top_k};
    """
    vector_query_without_index = f"""
    USE {settings.nebula_space};
    MATCH (p:Passage)
    RETURN
      p.Passage.doc_slug AS doc_slug,
      p.Passage.section_id AS section_id,
      p.Passage.passage_id AS passage_id,
      p.Passage.section_label AS section_label,
      p.Passage.section_type AS section_type,
      p.Passage.section_number AS section_number,
      p.Passage.raw_text AS raw_text,
      p.Passage.normalized_text AS normalized_text
    ORDER BY vector_distance(p.Passage.embedding, [{embedding_literal}], "cosine") ASC
    LIMIT {top_k};
    """
    passage_scan_query = f"""
    USE {settings.nebula_space};
    MATCH (p:Passage)
    RETURN
      p.Passage.doc_slug AS doc_slug,
      p.Passage.section_id AS section_id,
      p.Passage.passage_id AS passage_id,
      p.Passage.section_label AS section_label,
      p.Passage.section_type AS section_type,
      p.Passage.section_number AS section_number,
      p.Passage.raw_text AS raw_text,
      p.Passage.normalized_text AS normalized_text,
      p.Passage.embedding AS embedding
    LIMIT {settings.nebula_passage_scan_limit};
    """

    pool = _connect_pool()
    session = _open_session(pool)
    try:
        for query in (vector_query_with_index, vector_query_without_index):
            try:
                rows = _run_query_rows(session, query)
                if rows:
                    return [
                        {
                            **row,
                            "source": "passage_semantic",
                            "score": float(top_k - idx) / max(1, top_k),
                        }
                        for idx, row in enumerate(rows, start=1)
                    ]
            except Exception:
                continue

        scanned_rows = _run_query_rows(session, passage_scan_query)
        scored: list[dict[str, Any]] = []
        for row in scanned_rows:
            section_vector = _parse_embedding(row.get("embedding"))
            if section_vector is None:
                continue
            similarity = _cosine_similarity(query_embedding, section_vector)
            if similarity <= 0:
                continue
            scored.append(
                {
                    "source": "passage_semantic",
                    "doc_slug": str(row.get("doc_slug", "")),
                    "section_id": str(row.get("section_id", "")),
                    "passage_id": str(row.get("passage_id", "")),
                    "section_label": str(row.get("section_label", "")),
                    "section_type": str(row.get("section_type", "")),
                    "section_number": str(row.get("section_number", "")),
                    "raw_text": str(row.get("raw_text", "")),
                    "normalized_text": str(row.get("normalized_text", "")),
                    "score": similarity,
                }
            )
        scored.sort(key=lambda item: float(item["score"]), reverse=True)
        return scored[:top_k]
    finally:
        with suppress(Exception):
            session.release()


def _score_keyword_match(tokens: list[str], normalized_query: str, haystack: str) -> int:
    if not haystack:
        return 0
    normalized_haystack = _normalize_text(haystack)
    unique_hits = 0
    frequency_hits = 0
    for token in tokens:
        if token in normalized_haystack:
            unique_hits += 1
            frequency_hits += min(2, normalized_haystack.count(token))
    if unique_hits == 0:
        return 0

    score = unique_hits * 4 + frequency_hits
    if normalized_query and len(normalized_query) >= 6 and normalized_query in normalized_haystack:
        score += 8
    return score


def _run_passage_keyword_query_sync(query_text: str, top_k: int) -> list[dict[str, Any]]:
    passage_scan_query = f"""
    USE {settings.nebula_space};
    MATCH (p:Passage)
    RETURN
      p.Passage.doc_slug AS doc_slug,
      p.Passage.section_id AS section_id,
      p.Passage.passage_id AS passage_id,
      p.Passage.section_label AS section_label,
      p.Passage.section_type AS section_type,
      p.Passage.section_number AS section_number,
      p.Passage.raw_text AS raw_text,
      p.Passage.normalized_text AS normalized_text
    LIMIT {settings.nebula_passage_scan_limit};
    """
    tokens = _tokenize_query(query_text, include_numeric=False)
    normalized_query = _normalize_text(query_text)
    if not tokens:
        return []

    pool = _connect_pool()
    session = _open_session(pool)
    try:
        scanned_rows = _run_query_rows(session, passage_scan_query)
        scored: list[dict[str, Any]] = []
        for row in scanned_rows:
            normalized_text = str(row.get("normalized_text", ""))
            raw_text = str(row.get("raw_text", ""))
            score = _score_keyword_match(tokens, normalized_query, normalized_text)
            if score <= 0 and raw_text:
                score = _score_keyword_match(tokens, normalized_query, raw_text)
            if score <= 0:
                continue
            scored.append(
                {
                    "source": "passage_keyword",
                    "doc_slug": str(row.get("doc_slug", "")),
                    "section_id": str(row.get("section_id", "")),
                    "passage_id": str(row.get("passage_id", "")),
                    "section_label": str(row.get("section_label", "")),
                    "section_type": str(row.get("section_type", "")),
                    "section_number": str(row.get("section_number", "")),
                    "raw_text": raw_text,
                    "normalized_text": normalized_text,
                    "score": float(score),
                }
            )
        scored.sort(key=lambda item: float(item["score"]), reverse=True)
        return scored[:top_k]
    finally:
        with suppress(Exception):
            session.release()


def _run_passages_by_doc_slug_sync(doc_slug: str, query_text: str, top_k: int) -> list[dict[str, Any]]:
    escaped_slug = _escape_nql(doc_slug)
    query = f"""
    USE {settings.nebula_space};
    MATCH (p:Passage)
    WHERE p.Passage.doc_slug == "{escaped_slug}"
    RETURN
      p.Passage.doc_slug AS doc_slug,
      p.Passage.section_id AS section_id,
      p.Passage.passage_id AS passage_id,
      p.Passage.section_label AS section_label,
      p.Passage.section_type AS section_type,
      p.Passage.section_number AS section_number,
      p.Passage.raw_text AS raw_text,
      p.Passage.normalized_text AS normalized_text
    LIMIT 5000;
    """
    tokens = _tokenize_query(query_text, include_numeric=False)
    normalized_query = _normalize_text(query_text)

    pool = _connect_pool()
    session = _open_session(pool)
    try:
        rows = _run_query_rows(session, query)
        scored: list[dict[str, Any]] = []
        fallbacks: list[dict[str, Any]] = []
        for row in rows:
            normalized_text = str(row.get("normalized_text", ""))
            raw_text = str(row.get("raw_text", ""))
            haystack = normalized_text or raw_text
            if not haystack.strip():
                continue

            score = _score_keyword_match(tokens, normalized_query, normalized_text)
            if score <= 0 and raw_text:
                score = _score_keyword_match(tokens, normalized_query, raw_text)
            normalized_row = {
                "source": "passage_doc_focus",
                "doc_slug": str(row.get("doc_slug", "")),
                "section_id": str(row.get("section_id", "")),
                "passage_id": str(row.get("passage_id", "")),
                "section_label": str(row.get("section_label", "")),
                "section_type": str(row.get("section_type", "")),
                "section_number": str(row.get("section_number", "")),
                "raw_text": raw_text,
                "normalized_text": normalized_text,
                "score": float(score) if score > 0 else 0.05,
            }
            if score > 0:
                scored.append(normalized_row)
            elif len(fallbacks) < max(top_k * 2, 6):
                fallbacks.append(normalized_row)

        scored.sort(key=lambda item: float(item.get("score", 0.0)), reverse=True)
        if len(scored) < top_k:
            scored.extend(fallbacks[: max(0, top_k - len(scored))])
        return scored[:top_k]
    finally:
        with suppress(Exception):
            session.release()


def _run_document_metadata_query_sync(query_text: str, top_k: int) -> list[dict[str, Any]]:
    query = f"""
    USE {settings.nebula_space};
    MATCH (d:Document)
    RETURN DISTINCT
      d.Document.doc_id AS doc_id,
      d.Document.doc_slug AS doc_slug,
      d.Document.title_ar AS title_ar,
      d.Document.title_en AS title_en,
      d.Document.doc_type AS doc_type,
      d.Document.doc_number AS doc_number,
      d.Document.issue_year AS issue_year,
      d.Document.publication_date AS publication_date,
      d.Document.effective_date AS effective_date,
      d.Document.status_normalized AS status_normalized,
      d.Document.primary_topic AS primary_topic,
      d.Document.primary_topic_ar AS primary_topic_ar,
      d.Document.legal_basis_text AS legal_basis_text
    LIMIT 1000;
    """
    hints = _extract_query_hints(query_text)
    tokens = _tokenize_query(query_text)
    if not hints["doc_number"] and not hints["issue_year"]:
        tokens = [token for token in tokens if not token.isdigit()]
    if not tokens and hints["title_hint"]:
        tokens = [token for token in hints["title_hint"].split(" ") if token]
    normalized_query = hints["normalized_query"]
    if not tokens:
        return []

    pool = _connect_pool()
    session = _open_session(pool)
    try:
        rows = _run_query_rows(session, query)
        scored: list[dict[str, Any]] = []
        title_hint = _normalize_text(hints["title_hint"])
        for row in rows:
            haystack = " ".join(
                [
                    str(row.get("title_ar", "")),
                    str(row.get("title_en", "")),
                    str(row.get("doc_slug", "")),
                    str(row.get("doc_type", "")),
                    str(row.get("doc_number", "")),
                    str(row.get("issue_year", "")),
                    str(row.get("primary_topic", "")),
                    str(row.get("primary_topic_ar", "")),
                    str(row.get("legal_basis_text", "")),
                ]
            )
            score = _score_keyword_match(tokens, normalized_query, haystack)
            title_haystack = _normalize_text(f"{row.get('title_ar', '')} {row.get('title_en', '')}")
            doc_type_value = _normalize_text(str(row.get("doc_type", "")))
            doc_number = str(row.get("doc_number", "")).strip()
            issue_year = str(row.get("issue_year", "")).strip()

            if hints["doc_number"] and doc_number and hints["doc_number"] == doc_number:
                score += 20
            if hints["issue_year"] and issue_year and hints["issue_year"] == issue_year:
                score += 20
            if hints["doc_number"] and hints["issue_year"] and hints["doc_number"] == doc_number and hints["issue_year"] == issue_year:
                score += 20

            for marker, doc_type_candidates in _DOC_TYPE_HINTS.items():
                marker_normalized = _normalize_text(marker)
                if marker_normalized and marker_normalized in normalized_query:
                    if any(candidate in doc_type_value for candidate in doc_type_candidates):
                        score += 8
                    break
            if "قانون" in normalized_query and "law" in doc_type_value:
                score += 12
            if "قانون" in normalized_query and "regulation" in doc_type_value:
                score -= 6

            if title_hint:
                if title_hint in title_haystack:
                    score += 40
                else:
                    overlap = sum(1 for token in title_hint.split(" ") if token and token in title_haystack)
                    score += overlap * 6

            if score <= 0:
                continue
            summary = " | ".join(
                piece
                for piece in [
                    str(row.get("title_ar", "")),
                    str(row.get("doc_type", "")),
                    str(row.get("doc_number", "")),
                    str(row.get("issue_year", "")),
                    str(row.get("legal_basis_text", ""))[:220],
                ]
                if piece
            )
            scored.append(
                {
                    "source": "metadata_search",
                    "doc_id": str(row.get("doc_id", "")),
                    "doc_slug": str(row.get("doc_slug", "")),
                    "title_ar": str(row.get("title_ar", "")),
                    "title_en": str(row.get("title_en", "")),
                    "section_id": "",
                    "passage_id": "",
                    "section_label": "metadata",
                    "raw_text": summary,
                    "normalized_text": summary,
                    "score": float(score),
                }
            )
        scored.sort(key=lambda item: float(item["score"]), reverse=True)
        return scored[:top_k]
    finally:
        with suppress(Exception):
            session.release()


def _run_traversal_query_sync(node_ref: str, max_hops: int) -> list[dict[str, Any]]:
    escaped_ref = node_ref.replace('"', '\\"')
    relation_edges = "AMENDS|REPEALS|BASED_ON|IMPLEMENTS|SUPPLEMENTS|SUPERSEDES|REFERS_TO"

    doc_query = f"""
    USE {settings.nebula_space};
    MATCH (v:Document)-[e:{relation_edges}]->(n:Document)
    WHERE id(v) == "{escaped_ref}" OR v.Document.doc_slug == "{escaped_ref}"
    RETURN
      id(v) AS source_id,
      type(e) AS edge_type,
      id(n) AS target_id,
      n.Document.doc_slug AS target_doc_slug,
      n.Document.title_ar AS target_title_ar,
      "" AS target_section_label
    LIMIT 25;
    """

    section_query = f"""
    USE {settings.nebula_space};
    MATCH (v:Section)-[e:{relation_edges}]->(n)
    WHERE v.Section.section_id == "{escaped_ref}" OR v.Section.doc_slug == "{escaped_ref}"
    RETURN
      id(v) AS source_id,
      type(e) AS edge_type,
      id(n) AS target_id,
      n.Document.doc_slug AS target_doc_slug,
      n.Document.title_ar AS target_title_ar,
      n.Section.section_label AS target_section_label
    LIMIT 25;
    """

    pool = _connect_pool()
    session = _open_session(pool)
    try:
            merged_rows: list[dict[str, Any]] = []
            for query in (doc_query, section_query):
                try:
                    merged_rows.extend(_run_query_rows(session, query))
                except Exception:
                    continue

            unique: list[dict[str, Any]] = []
            seen: set[tuple[str, str, str]] = set()
            for row in merged_rows:
                key = (
                    str(row.get("source_id", "")),
                    str(row.get("edge_type", "")),
                    str(row.get("target_id", "")),
                )
                if key in seen:
                    continue
                seen.add(key)
                unique.append(row)
            return unique[: max(1, 25 * max_hops)]
    finally:
        with suppress(Exception):
            session.release()


def _run_list_documents_sync() -> list[dict[str, Any]]:
    query = f"""
    USE {settings.nebula_space};
    MATCH (d:Document)
    RETURN
      d.Document.doc_id AS doc_id,
      d.Document.doc_slug AS doc_slug,
      d.Document.title_ar AS title_ar,
      d.Document.title_en AS title_en,
      d.Document.doc_type AS doc_type,
      d.Document.doc_number AS doc_number,
      d.Document.issue_year AS issue_year,
      d.Document.publication_date AS publication_date,
      d.Document.effective_date AS effective_date,
      d.Document.status_normalized AS status_normalized,
      d.Document.primary_topic_ar AS primary_topic_ar,
      d.Document.legal_basis_text AS legal_basis_text
    LIMIT 5000;
    """
    pool = _connect_pool()
    session = _open_session(pool)
    try:
        return _run_query_rows(session, query)
    finally:
        with suppress(Exception):
            session.release()


def _section_sort_key(section: dict[str, Any]) -> tuple[int, str, str]:
    try:
        display_order = int(str(section.get("display_order", "")).strip())
    except ValueError:
        display_order = 10**9
    return (
        display_order,
        str(section.get("section_number", "")),
        str(section.get("section_id", "")),
    )


def _run_get_document_sections_sync(doc_slug: str) -> list[dict[str, Any]]:
    escaped = doc_slug.replace('"', '\\"')
    doc_query = f"""
    USE {settings.nebula_space};
    MATCH (d:Document)
    WHERE d.Document.doc_slug == "{escaped}"
    RETURN
      d.Document.doc_id AS doc_id,
      d.Document.doc_slug AS doc_slug,
      d.Document.title_ar AS title_ar,
      d.Document.title_en AS title_en,
      d.Document.doc_type AS doc_type,
      d.Document.doc_number AS doc_number,
      d.Document.issue_year AS issue_year,
      d.Document.publication_date AS publication_date,
      d.Document.effective_date AS effective_date,
      d.Document.status_normalized AS status_normalized,
      d.Document.primary_topic_ar AS primary_topic_ar
    LIMIT 1;
    """
    sections_query = f"""
    USE {settings.nebula_space};
    MATCH (s:Section)
    WHERE s.Section.doc_slug == "{escaped}"
    RETURN
      s.Section.section_id AS section_id,
      s.Section.section_label AS section_label,
      s.Section.raw_text AS raw_text,
      s.Section.normalized_text AS normalized_text,
      s.Section.section_type AS section_type,
      s.Section.section_number AS section_number,
      s.Section.parent_section_id AS parent_section_id,
      s.Section.display_order AS display_order,
      s.Section.version_id AS version_id
    LIMIT 5000;
    """
    pool = _connect_pool()
    session = _open_session(pool)
    try:
        doc_rows = _run_query_rows(session, doc_query)
        if not doc_rows:
            return []
        section_rows = _run_query_rows(session, sections_query)
        deduped: dict[str, dict[str, Any]] = {}
        for row in section_rows:
            section_id = str(row.get("section_id", ""))
            if not section_id:
                continue
            deduped[section_id] = {
                "section_id": section_id,
                "section_label": str(row.get("section_label", "")),
                "raw_text": str(row.get("raw_text", "")),
                "normalized_text": str(row.get("normalized_text", "")),
                "section_type": str(row.get("section_type", "")),
                "section_number": str(row.get("section_number", "")),
                "parent_section_id": str(row.get("parent_section_id", "")),
                "display_order": str(row.get("display_order", "")),
                "version_id": str(row.get("version_id", "")),
            }
        ordered_sections = sorted(deduped.values(), key=_section_sort_key)
        doc_info = doc_rows[0]
        return [
            {
                "doc_slug": str(doc_info.get("doc_slug", escaped)),
                "doc_id": str(doc_info.get("doc_id", "")),
                "title_ar": str(doc_info.get("title_ar", "")),
                "title_en": str(doc_info.get("title_en", "")),
                "doc_type": str(doc_info.get("doc_type", "")),
                "doc_number": str(doc_info.get("doc_number", "")),
                "issue_year": str(doc_info.get("issue_year", "")),
                "publication_date": str(doc_info.get("publication_date", "")),
                "effective_date": str(doc_info.get("effective_date", "")),
                "status_normalized": str(doc_info.get("status_normalized", "")),
                "primary_topic_ar": str(doc_info.get("primary_topic_ar", "")),
                "sections": ordered_sections,
            }
        ]
    finally:
        with suppress(Exception):
            session.release()


async def query_documents_by_metadata(query_text: str, top_k: int = 3) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_document_metadata_query_sync, query_text, top_k)


async def query_similar_passages_by_embedding(query_embedding: list[float], top_k: int = 4) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_passage_vector_query_sync, query_embedding, top_k)


async def query_passages_by_keyword(query_text: str, top_k: int = 4) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_passage_keyword_query_sync, query_text, top_k)


async def query_similar_sections_by_embedding(query_embedding: list[float], top_k: int = 4) -> list[dict[str, Any]]:
    return await query_similar_passages_by_embedding(query_embedding, top_k=top_k)


async def query_sections_by_keyword(query_text: str, top_k: int = 4) -> list[dict[str, Any]]:
    return await query_passages_by_keyword(query_text, top_k=top_k)


async def query_passages_by_doc_slug(doc_slug: str, query_text: str, top_k: int = 6) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_passages_by_doc_slug_sync, doc_slug, query_text, top_k)


async def query_hybrid_context(
    *,
    query_text: str,
    query_embedding: list[float] | None,
    top_k: int = 6,
) -> list[dict[str, Any]]:
    hints = _extract_query_hints(query_text)
    metadata_task = asyncio.create_task(query_documents_by_metadata(query_text, top_k=3))
    keyword_task = asyncio.create_task(query_passages_by_keyword(query_text, top_k=max(top_k, 4)))

    semantic_rows: list[dict[str, Any]] = []
    if query_embedding:
        try:
            semantic_rows = await query_similar_passages_by_embedding(query_embedding, top_k=max(top_k, 4))
        except Exception:
            semantic_rows = []

    metadata_rows, keyword_rows = await asyncio.gather(metadata_task, keyword_task)
    merged_rows = _merge_ranked_rows(metadata_rows, semantic_rows, keyword_rows, top_k=top_k)

    has_explicit_doc_hint = bool(hints["doc_number"] or hints["issue_year"] or hints["title_hint"])
    if has_explicit_doc_hint and metadata_rows:
        preferred = dict(metadata_rows[0])
        preferred_slug = str(preferred.get("doc_slug", "")).strip()
        focused_passages = (
            await query_passages_by_doc_slug(preferred_slug, query_text, top_k=max(4, top_k))
            if preferred_slug
            else []
        )
        preferred_key = (
            str(preferred.get("doc_slug", "")),
            str(preferred.get("section_id", "")),
            str(preferred.get("passage_id", "")),
        )
        prioritized: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, str, str]] = set()

        for item in [*focused_passages, *merged_rows]:
            key = (
                str(item.get("doc_slug", "")),
                str(item.get("section_id", "")),
                str(item.get("passage_id", "")),
            )
            if key in seen_keys:
                continue
            seen_keys.add(key)
            prioritized.append(item)

        if preferred_key not in seen_keys:
            prioritized.insert(0, preferred)
        else:
            prioritized = [preferred] + [
                item
                for item in prioritized
                if (
                    str(item.get("doc_slug", "")),
                    str(item.get("section_id", "")),
                    str(item.get("passage_id", "")),
                ) != preferred_key
            ]
        merged_rows = prioritized
        merged_rows = merged_rows[:top_k]

    return await asyncio.to_thread(_enrich_rows_with_titles_sync, merged_rows)


async def query_legal_graph_neighbors(node_ref: str, max_hops: int = 2) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_traversal_query_sync, node_ref, max_hops)


async def list_all_documents() -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_list_documents_sync)


async def get_document_sections(doc_slug: str) -> dict[str, Any] | None:
    rows = await asyncio.to_thread(_run_get_document_sections_sync, doc_slug)
    return rows[0] if rows else None


def _run_document_relations_sync(doc_slug: str) -> list[dict[str, Any]]:
    escaped = doc_slug.replace('"', '\\"')
    relation_edges = "AMENDS|REPEALS|BASED_ON|IMPLEMENTS|SUPPLEMENTS|SUPERSEDES|REFERS_TO"
    query = f"""
    USE {settings.nebula_space};
    MATCH (s:Document)-[e:{relation_edges}]->(t:Document)
    WHERE s.Document.doc_slug == "{escaped}" OR t.Document.doc_slug == "{escaped}"
    RETURN
      s.Document.doc_slug AS source_doc_slug,
      t.Document.doc_slug AS target_doc_slug,
      type(e) AS edge_type,
      s.Document.title_ar AS source_title_ar,
      t.Document.title_ar AS target_title_ar
    LIMIT 500;
    """
    pool = _connect_pool()
    session = _open_session(pool)
    try:
        return _run_query_rows(session, query)
    except Exception:
        return []
    finally:
        with suppress(Exception):
            session.release()


def _run_document_conflicts_sync(doc_slug: str) -> list[dict[str, Any]]:
    # Conflict-like legal relations as a pragmatic default.
    escaped = doc_slug.replace('"', '\\"')
    conflict_edges = "REPEALS|SUPERSEDES|AMENDS"
    query = f"""
    USE {settings.nebula_space};
    MATCH (s:Document)-[e:{conflict_edges}]->(t:Document)
    WHERE s.Document.doc_slug == "{escaped}" OR t.Document.doc_slug == "{escaped}"
    RETURN
      s.Document.doc_slug AS source_doc_slug,
      t.Document.doc_slug AS target_doc_slug,
      type(e) AS edge_type,
      s.Document.title_ar AS source_title_ar,
      t.Document.title_ar AS target_title_ar
    LIMIT 500;
    """
    pool = _connect_pool()
    session = _open_session(pool)
    try:
        return _run_query_rows(session, query)
    except Exception:
        return []
    finally:
        with suppress(Exception):
            session.release()


def _run_document_versions_sync(doc_slug: str) -> list[dict[str, Any]]:
    # Version rows are derived from section.version_id when Version nodes are absent.
    document = _run_get_document_sections_sync(doc_slug)
    if not document:
        return []

    doc = document[0]
    seen: set[str] = set()
    rows: list[dict[str, Any]] = []
    for section in doc.get("sections", []):
        version_id = str(section.get("version_id", "")).strip()
        if not version_id or version_id in seen:
            continue
        seen.add(version_id)
        rows.append(
            {
                "doc_slug": str(doc.get("doc_slug", doc_slug)),
                "version_id": version_id,
                "version_label": version_id,
                "issue_date": str(doc.get("publication_date", "")),
                "section_id": str(section.get("section_id", "")),
                "section_label": str(section.get("section_label", "")),
            }
        )
    return rows


async def query_document_relations(doc_slug: str) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_document_relations_sync, doc_slug)


async def query_document_conflicts(doc_slug: str) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_document_conflicts_sync, doc_slug)


async def query_document_versions(doc_slug: str) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_document_versions_sync, doc_slug)
