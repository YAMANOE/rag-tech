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
        expanded = list(filtered)
        for token in filtered:
            hint = _EN_ARABIC_LEGAL_HINTS.get(token)
            if hint and hint not in expanded:
                expanded.append(hint)
        return expanded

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
                if idx >= len(values):
                    continue
                if not isinstance(col, str):
                    continue

                value_obj = values[idx]
                if isinstance(value_obj, dict):
                    row_dict[col] = value_obj.get("sVal") or value_obj.get("value") or value_obj
                else:
                    row_dict[col] = value_obj

            if row_dict:
                rows.append(row_dict)

    return rows


def _run_vector_query_sync(query_embedding: list[float], top_k: int) -> list[dict[str, Any]]:
    embedding_literal = ",".join(f"{v:.8f}" for v in query_embedding)

    vector_query_with_index = f"""
    USE {settings.nebula_space};
    LOOKUP ON Section
    YIELD
      Section.doc_slug AS doc_slug,
      Section.section_label AS section_label,
            Section.normalized_text AS normalized_text,
            Section.raw_text AS raw_text
    USING INDEX section_embedding_index
    ORDER BY vector_distance(Section.embedding, [{embedding_literal}], "cosine") ASC
    LIMIT {top_k};
    """

    vector_query_without_index = f"""
    USE {settings.nebula_space};
    MATCH (s:Section)
    RETURN
      s.Section.doc_slug AS doc_slug,
      s.Section.section_label AS section_label,
            s.Section.normalized_text AS normalized_text,
            s.Section.raw_text AS raw_text
    ORDER BY vector_distance(s.Section.embedding, [{embedding_literal}], "cosine") ASC
    LIMIT {top_k};
    """

    section_scan_query = f"""
    USE {settings.nebula_space};
    MATCH (s:Section)
    RETURN
      s.Section.doc_slug AS doc_slug,
      s.Section.section_label AS section_label,
      s.Section.normalized_text AS normalized_text,
    s.Section.raw_text AS raw_text,
      s.Section.embedding AS embedding
        LIMIT {settings.nebula_section_scan_limit};
    """

    pool = _connect_pool()
    session = _open_session(pool)
    try:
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

                try:
                    section_vector_raw = json.loads(emb_value)
                    if not isinstance(section_vector_raw, list):
                        continue
                    section_vector = [float(v) for v in section_vector_raw]
                except Exception:
                    continue

                if len(section_vector) != len(query_embedding):
                    continue

                dot = 0.0
                q_norm = 0.0
                s_norm = 0.0
                for idx, qv in enumerate(query_embedding):
                    sv = section_vector[idx]
                    dot += qv * sv
                    q_norm += qv * qv
                    s_norm += sv * sv

                if q_norm <= 0.0 or s_norm <= 0.0:
                    continue

                similarity = dot / (math.sqrt(q_norm) * math.sqrt(s_norm))
                scored.append(
                    (
                        similarity,
                        {
                            "doc_slug": row.get("doc_slug", ""),
                            "section_label": row.get("section_label", ""),
                            "normalized_text": row.get("normalized_text", ""),
                            "raw_text": row.get("raw_text", ""),
                        },
                    )
                )

            scored.sort(key=lambda item: item[0], reverse=True)
            return [item[1] for item in scored[:top_k]]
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
      n.Section.section_label AS target_section_label
    LIMIT 25;
    """

    pool = _connect_pool()
    session = _open_session(pool)
    try:
            merged_rows: list[dict[str, Any]] = []
            for query in (doc_query, section_query):
                try:
                    raw = session.execute_json(query)
                    parsed = json.loads(raw)
                    merged_rows.extend(_extract_rows(parsed))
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


def _run_list_documents_sync() -> list[dict[str, Any]]:
    query = f"""
    USE {settings.nebula_space};
    MATCH (d:Document)
    RETURN
      d.Document.doc_id AS doc_id,
      d.Document.doc_slug AS doc_slug,
      d.Document.title_ar AS title_ar,
      d.Document.title_en AS title_en
    LIMIT 500;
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


def _run_get_document_sections_sync(doc_slug: str) -> list[dict[str, Any]]:
    escaped = doc_slug.replace('"', '\\"')
    # First get Document metadata
    doc_query = f"""
    USE {settings.nebula_space};
    MATCH (d:Document)
    WHERE d.Document.doc_slug == "{escaped}"
    RETURN
      d.Document.doc_id AS doc_id,
      d.Document.doc_slug AS doc_slug,
      d.Document.title_ar AS title_ar,
      d.Document.title_en AS title_en
    LIMIT 1;
    """
    # Then get all sections
    sections_query = f"""
    USE {settings.nebula_space};
    MATCH (s:Section)
    WHERE s.Section.doc_slug == "{escaped}"
    RETURN
      s.Section.section_id AS section_id,
      s.Section.section_label AS section_label,
      s.Section.normalized_text AS normalized_text
    LIMIT 500;
    """
    pool = _connect_pool()
    session = _open_session(pool)
    try:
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
    finally:
        with suppress(Exception):
            session.release()


async def list_all_documents() -> list[dict[str, Any]]:
    return await asyncio.to_thread(_run_list_documents_sync)


async def get_document_sections(doc_slug: str) -> dict[str, Any] | None:
    rows = await asyncio.to_thread(_run_get_document_sections_sync, doc_slug)
    return rows[0] if rows else None
