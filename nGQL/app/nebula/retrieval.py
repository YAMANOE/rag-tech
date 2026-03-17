from __future__ import annotations

import asyncio
import json
import math
import re
import threading
from contextlib import suppress
from typing import Any

from nebula3.Config import Config
from nebula3.gclient.net import ConnectionPool

from app.core.config import settings


_ARABIC_STOPWORDS = {
    "في", "من", "على", "الى", "إلى", "عن", "ما", "ماذا", "هل", "هذا", "هذه", "ذلك", "تلك",
    "هو", "هي", "و", "أو", "ثم", "كما", "مع", "بعد", "قبل", "ضمن", "حسب", "بموجب", "رقم",
    "لسنة", "القانون", "قانون", "النظام", "نظام", "الاساس", "الأساس", "القانوني",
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
    "law": "قانون",
    "article": "مادة",
    "constitution": "دستور",
    "criminal": "جنائي",
    "crime": "جريمة",
    "amendment": "تعديل",
    "draft": "مسودة",
}

_pool_singleton: ConnectionPool | None = None
_pool_lock = threading.Lock()


def _normalize_text(value: str) -> str:
    text = value.lower()
    text = text.replace("\u0640", "")
    text = re.sub(r"[\u064b-\u065f]", "", text)
    text = re.sub(r"[^\w\s\u0600-\u06FF]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _tokenize_query(query_text: str) -> list[str]:
    normalized = _normalize_text(query_text)
    tokens = [token for token in normalized.split(" ") if len(token) >= 2]
    filtered: list[str] = []
    for token in tokens:
        if token in _ARABIC_STOPWORDS or token in _EN_STOPWORDS:
            continue
        filtered.append(token)
    if filtered:
<<<<<<< HEAD
        return filtered
=======
        expanded = list(filtered)
        for token in filtered:
            hint = _EN_ARABIC_LEGAL_HINTS.get(token)
            if hint and hint not in expanded:
                expanded.append(hint)
        return expanded

>>>>>>> origin/khaled
    return tokens[:6]


def _connect_pool() -> ConnectionPool:
    global _pool_singleton

    if _pool_singleton is not None:
        return _pool_singleton

    with _pool_lock:
        if _pool_singleton is not None:
            return _pool_singleton

        cfg = Config()
        cfg.max_connection_pool_size = 12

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
    for username, password in credentials:
        with suppress(Exception):
            session = pool.get_session(username, password)
            if session is not None:
                return session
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


def _run_passage_vector_query_sync(query_embedding: list[float], top_k: int) -> list[dict[str, Any]]:
    embedding_literal = ",".join(f"{value:.8f}" for value in query_embedding)
    vector_query_with_index = f"""
    USE {settings.nebula_space};
    LOOKUP ON Passage
    YIELD
<<<<<<< HEAD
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
=======
      Section.doc_slug AS doc_slug,
      Section.section_label AS section_label,
            Section.normalized_text AS normalized_text,
            Section.raw_text AS raw_text
    USING INDEX section_embedding_index
    ORDER BY vector_distance(Section.embedding, [{embedding_literal}], "cosine") ASC
>>>>>>> origin/khaled
    LIMIT {top_k};
    """
    vector_query_without_index = f"""
    USE {settings.nebula_space};
    MATCH (p:Passage)
    RETURN
<<<<<<< HEAD
      p.Passage.doc_slug AS doc_slug,
      p.Passage.section_id AS section_id,
      p.Passage.passage_id AS passage_id,
      p.Passage.section_label AS section_label,
      p.Passage.section_type AS section_type,
      p.Passage.section_number AS section_number,
      p.Passage.raw_text AS raw_text,
      p.Passage.normalized_text AS normalized_text
    ORDER BY vector_distance(p.Passage.embedding, [{embedding_literal}], "cosine") ASC
=======
      s.Section.doc_slug AS doc_slug,
      s.Section.section_label AS section_label,
            s.Section.normalized_text AS normalized_text,
            s.Section.raw_text AS raw_text
    ORDER BY vector_distance(s.Section.embedding, [{embedding_literal}], "cosine") ASC
>>>>>>> origin/khaled
    LIMIT {top_k};
    """
    passage_scan_query = f"""
    USE {settings.nebula_space};
    MATCH (p:Passage)
    RETURN
<<<<<<< HEAD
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
=======
      s.Section.doc_slug AS doc_slug,
      s.Section.section_label AS section_label,
      s.Section.normalized_text AS normalized_text,
    s.Section.raw_text AS raw_text,
      s.Section.embedding AS embedding
        LIMIT {settings.nebula_section_scan_limit};
>>>>>>> origin/khaled
    """

    pool = _connect_pool()
    session = _open_session(pool)
    try:
<<<<<<< HEAD
        session = _open_session(pool)
        try:
            for query in (vector_query_with_index, vector_query_without_index):
=======
            try:
                raw = session.execute_json(vector_query_with_index)
                parsed = json.loads(raw)
                rows = _extract_rows(parsed)
                if rows:
                    return rows
            except Exception:
                pass

            try:
                raw = session.execute_json(vector_query_without_index)
                parsed = json.loads(raw)
                rows = _extract_rows(parsed)
                if rows:
                    return rows
            except Exception:
                pass

            raw = session.execute_json(section_scan_query)
            parsed = json.loads(raw)
            scanned_rows = _extract_rows(parsed)

            scored: list[tuple[float, dict[str, Any]]] = []
            for row in scanned_rows:
                emb_value = row.get("embedding")
                if not isinstance(emb_value, str) or not emb_value.strip():
                    continue

>>>>>>> origin/khaled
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
<<<<<<< HEAD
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
=======
                    (
                        similarity,
                        {
                            "doc_slug": row.get("doc_slug", ""),
                            "section_label": row.get("section_label", ""),
                            "normalized_text": row.get("normalized_text", ""),
                            "raw_text": row.get("raw_text", ""),
                        },
                    )
>>>>>>> origin/khaled
                )
            scored.sort(key=lambda item: float(item["score"]), reverse=True)
            return scored[:top_k]
        finally:
            with suppress(Exception):
                session.release()
    finally:
        with suppress(Exception):
            pool.close()

<<<<<<< HEAD

def _score_keyword_match(tokens: list[str], normalized_query: str, haystack: str) -> int:
    if not haystack:
        return 0
    normalized_haystack = _normalize_text(haystack)
    score = 0
    for token in tokens:
        if token in normalized_haystack:
            score += normalized_haystack.count(token) * 2
    if normalized_query and normalized_query in normalized_haystack:
        score += 5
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
    tokens = _tokenize_query(query_text)
    normalized_query = _normalize_text(query_text)
    if not tokens:
        return []

    pool = _connect_pool()
    try:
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
    finally:
        with suppress(Exception):
            pool.close()


def _run_document_metadata_query_sync(query_text: str, top_k: int) -> list[dict[str, Any]]:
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
      d.Document.primary_topic AS primary_topic,
      d.Document.primary_topic_ar AS primary_topic_ar,
      d.Document.legal_basis_text AS legal_basis_text
    LIMIT 1000;
    """
    tokens = _tokenize_query(query_text)
    normalized_query = _normalize_text(query_text)
    if not tokens:
        return []

    pool = _connect_pool()
    try:
        session = _open_session(pool)
        try:
            rows = _run_query_rows(session, query)
            scored: list[dict[str, Any]] = []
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
=======
            scored.sort(key=lambda item: item[0], reverse=True)
            return [item[1] for item in scored[:top_k]]
>>>>>>> origin/khaled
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


<<<<<<< HEAD
=======
async def query_similar_sections_by_embedding(query_embedding: list[float], top_k: int = 3) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_vector_query_sync, query_embedding, top_k)


def _run_keyword_query_sync(query_text: str, top_k: int) -> list[dict[str, Any]]:
    section_scan_query = f"""
    USE {settings.nebula_space};
    MATCH (s:Section)
    RETURN
      s.Section.doc_slug AS doc_slug,
      s.Section.section_label AS section_label,
            s.Section.normalized_text AS normalized_text,
            s.Section.raw_text AS raw_text
        LIMIT {settings.nebula_section_scan_limit};
    """

    normalized_query = _normalize_text(query_text)
    tokens = _tokenize_query(query_text)
    if not tokens:
        return []

    pool = _connect_pool()
    session = _open_session(pool)
    try:
            raw = session.execute_json(section_scan_query)
            parsed = json.loads(raw)
            scanned_rows = _extract_rows(parsed)

            scored: list[tuple[int, dict[str, Any]]] = []
            for row in scanned_rows:
                text = str(row.get("normalized_text", ""))
                if not text:
                    continue

                normalized_text = _normalize_text(text)

                score = 0
                for token in tokens:
                    if token in normalized_text:
                        score += normalized_text.count(token) * 2

                if normalized_query and normalized_query in normalized_text:
                    score += 5

                if score > 0:
                    scored.append(
                        (
                            score,
                            {
                                "doc_slug": row.get("doc_slug", ""),
                                "section_label": row.get("section_label", ""),
                                "normalized_text": text,
                                "raw_text": row.get("raw_text", ""),
                            },
                        )
                    )

            scored.sort(key=lambda item: item[0], reverse=True)
            return [item[1] for item in scored[:top_k]]
    finally:
        with suppress(Exception):
            session.release()


async def query_sections_by_keyword(query_text: str, top_k: int = 3) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_keyword_query_sync, query_text, top_k)


async def query_legal_graph_neighbors(node_ref: str, max_hops: int = 2) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_traversal_query_sync, node_ref, max_hops)


def _run_chronology_query_sync(doc_slug: str) -> list[dict[str, Any]]:
    escaped = doc_slug.replace('"', '\\"')
    query = f"""
    USE {settings.nebula_space};
    MATCH (d:Document)-[e:AMENDS|SUPERSEDES|REPEALS]->(n:Document)
    WHERE d.Document.doc_slug == "{escaped}" OR n.Document.doc_slug == "{escaped}"
    RETURN
      d.Document.doc_slug AS source_doc_slug,
      n.Document.doc_slug AS target_doc_slug,
      type(e) AS edge_type,
      d.Document.title_ar AS source_title_ar,
      n.Document.title_ar AS target_title_ar
    LIMIT 100;
    """

    pool = _connect_pool()
    session = _open_session(pool)
    try:
            raw = session.execute_json(query)
            parsed = json.loads(raw)
            return _extract_rows(parsed)
    finally:
        with suppress(Exception):
            session.release()


async def query_document_chronology(doc_slug: str) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_chronology_query_sync, doc_slug)


def _run_document_relations_sync(
    doc_slug: str,
    edge_types: list[str] | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    escaped = doc_slug.replace('"', '\\"')
    relation_edges = edge_types or [
        "AMENDS",
        "REPEALS",
        "BASED_ON",
        "IMPLEMENTS",
        "SUPPLEMENTS",
        "SUPERSEDES",
        "REFERS_TO",
    ]
    relation_edges = [edge.strip().upper() for edge in relation_edges if edge.strip()]
    if not relation_edges:
        return []

    edge_selector = "|".join(relation_edges)
    safe_limit = max(1, min(limit, 1000))
    query = f"""
    USE {settings.nebula_space};
    MATCH (a:Document)-[e:{edge_selector}]-(b:Document)
    WHERE a.Document.doc_slug == "{escaped}" OR b.Document.doc_slug == "{escaped}"
    RETURN
      a.Document.doc_slug AS source_doc_slug,
      b.Document.doc_slug AS target_doc_slug,
      type(e) AS edge_type,
      a.Document.title_ar AS source_title_ar,
      b.Document.title_ar AS target_title_ar
    LIMIT {safe_limit};
    """

    pool = _connect_pool()
    session = _open_session(pool)
    try:
            raw = session.execute_json(query)
            parsed = json.loads(raw)
            return _extract_rows(parsed)
    finally:
        with suppress(Exception):
            session.release()


def _run_document_conflicts_sync(doc_slug: str, limit: int = 200) -> list[dict[str, Any]]:
    return _run_document_relations_sync(
        doc_slug=doc_slug,
        edge_types=["AMENDS", "REPEALS", "SUPERSEDES"],
        limit=limit,
    )


def _run_document_versions_sync(doc_slug: str, limit: int = 500) -> list[dict[str, Any]]:
    escaped = doc_slug.replace('"', '\\"')
    safe_limit = max(1, min(limit, 2000))
    query = f"""
    USE {settings.nebula_space};
    MATCH (d:Document)-[:HAS_VERSION]->(v:Version)
    WHERE d.Document.doc_slug == "{escaped}"
    OPTIONAL MATCH (v)-[:HAS_SECTION]->(s:Section)
    RETURN
      d.Document.doc_slug AS doc_slug,
      v.Version.version_id AS version_id,
      v.Version.version_label AS version_label,
      v.Version.issue_date AS issue_date,
      s.Section.section_id AS section_id,
      s.Section.section_label AS section_label
    LIMIT {safe_limit};
    """

    pool = _connect_pool()
    session = _open_session(pool)
    try:
            raw = session.execute_json(query)
            parsed = json.loads(raw)
            return _extract_rows(parsed)
    finally:
        with suppress(Exception):
            session.release()


async def query_document_relations(
    doc_slug: str,
    edge_types: list[str] | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_document_relations_sync, doc_slug, edge_types, limit)


async def query_document_conflicts(doc_slug: str, limit: int = 200) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_document_conflicts_sync, doc_slug, limit)


async def query_document_versions(doc_slug: str, limit: int = 500) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_document_versions_sync, doc_slug, limit)


>>>>>>> origin/khaled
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
    LIMIT 1000;
    """
    pool = _connect_pool()
    session = _open_session(pool)
    try:
<<<<<<< HEAD
        session = _open_session(pool)
        try:
            return _run_query_rows(session, query)
        finally:
            with suppress(Exception):
                session.release()
=======
            raw = session.execute_json(query)
            parsed = json.loads(raw)
            return _extract_rows(parsed)
>>>>>>> origin/khaled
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
<<<<<<< HEAD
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
=======
            doc_rows: list[dict[str, Any]] = []
            try:
                raw = session.execute_json(doc_query)
                parsed = json.loads(raw)
                doc_rows = _extract_rows(parsed)
            except Exception:
                pass

            section_rows: list[dict[str, Any]] = []
            try:
                raw = session.execute_json(sections_query)
                parsed = json.loads(raw)
                section_rows = _extract_rows(parsed)
            except Exception:
                pass

            doc_info = doc_rows[0] if doc_rows else {}
            return [{
                "doc_slug": str(doc_info.get("doc_slug", escaped)),
                "doc_id": str(doc_info.get("doc_id", "")),
                "title_ar": str(doc_info.get("title_ar", "")),
                "title_en": str(doc_info.get("title_en", "")),
                "sections": [
                    {
                        "section_id": str(s.get("section_id", "")),
                        "section_label": str(s.get("section_label", "")),
                        "normalized_text": str(s.get("normalized_text", "")),
                    }
                    for s in section_rows
                ],
            }]
>>>>>>> origin/khaled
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


async def query_hybrid_context(
    *,
    query_text: str,
    query_embedding: list[float] | None,
    top_k: int = 6,
) -> list[dict[str, Any]]:
    metadata_task = asyncio.create_task(query_documents_by_metadata(query_text, top_k=3))
    keyword_task = asyncio.create_task(query_passages_by_keyword(query_text, top_k=max(top_k, 4)))

    semantic_rows: list[dict[str, Any]] = []
    if query_embedding:
        try:
            semantic_rows = await query_similar_passages_by_embedding(query_embedding, top_k=max(top_k, 4))
        except Exception:
            semantic_rows = []

    metadata_rows, keyword_rows = await asyncio.gather(metadata_task, keyword_task)
    return _merge_ranked_rows(metadata_rows, semantic_rows, keyword_rows, top_k=top_k)


async def query_legal_graph_neighbors(node_ref: str, max_hops: int = 2) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_traversal_query_sync, node_ref, max_hops)


async def list_all_documents() -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_list_documents_sync)


async def get_document_sections(doc_slug: str) -> dict[str, Any] | None:
    rows = await asyncio.to_thread(_run_get_document_sections_sync, doc_slug)
    return rows[0] if rows else None
