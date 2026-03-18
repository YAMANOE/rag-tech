from __future__ import annotations

import itertools
import json
from collections import defaultdict
from contextlib import suppress
from datetime import date
from typing import Any

from nebula3.Config import Config
from nebula3.gclient.net import ConnectionPool

from app.core.config import settings


DETECTOR_VERSION = "graph-conflict-engine-v1"
RELATIONSHIP_TYPES = "AMENDS|REPEALS|BASED_ON|IMPLEMENTS|SUPPLEMENTS|SUPERSEDES|REFERS_TO"
BASE_SCORES = {
    "supersession_overlap": 60,
    "circular_relation": 70,
    "contradictory_relation_pair": 55,
    "version_overlap": 65,
    "missing_legal_basis_link": 45,
    "orphan_reference_target": 50,
    "structural_orphan_version": 45,
    "duplicate_identity": 50,
}


def _connect_pool() -> ConnectionPool:
    cfg = Config()
    cfg.max_connection_pool_size = 256
    pool = ConnectionPool()
    if not pool.init([(settings.nebula_host, settings.nebula_port)], cfg):
        raise RuntimeError("Failed to initialize NebulaGraph connection pool.")
    return pool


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
    raise RuntimeError("Unable to authenticate to NebulaGraph.")


def _coerce_value(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    if "sVal" in value:
        return value["sVal"]
    if "iVal" in value:
        return int(value["iVal"])
    if "bVal" in value:
        return bool(value["bVal"])
    if "fVal" in value:
        return float(value["fVal"])
    if "nVal" in value:
        return None
    if "value" in value:
        return value["value"]
    return value


def _extract_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for result in payload.get("results", []):
        columns = result.get("columns", [])
        for item in result.get("data", []):
            row_values = item.get("row", [])
            row: dict[str, Any] = {}
            for index, column in enumerate(columns):
                if index < len(row_values) and isinstance(column, str):
                    row[column] = _coerce_value(row_values[index])
            if row:
                rows.append(row)
    return rows


def _run_query(session, query: str) -> list[dict[str, Any]]:
    raw = session.execute_json(query)
    parsed = json.loads(raw)
    return _extract_rows(parsed)


def _normalize_status(status: str | None) -> str:
    normalized = (status or "").strip().lower()
    if any(token in normalized for token in ("نافذ", "active", "current")):
        return "active"
    if any(token in normalized for token in ("ملغ", "repeal")):
        return "repealed"
    if any(token in normalized for token in ("supersed", "استبد")):
        return "superseded"
    return normalized or "unknown"


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except Exception:
        return None


def _score(conflict_type: str, source_doc: dict[str, Any], target_doc: dict[str, Any] | None = None, *, contradictory: bool = False) -> tuple[int, str]:
    score = BASE_SCORES[conflict_type]
    if _normalize_status(source_doc.get("status_normalized")) == "active":
        score += 10
    if target_doc and _normalize_status(target_doc.get("status_normalized")) == "active":
        score += 10
    if target_doc and source_doc.get("primary_topic") and source_doc.get("primary_topic") == target_doc.get("primary_topic"):
        score += 10
    if contradictory:
        score += 10
    if target_doc and not (target_doc.get("title_ar") or target_doc.get("title_en")):
        score += 10

    if score >= 70:
        return score, "critical"
    if score >= 40:
        return score, "major"
    return score, "minor"


def _conflict_key(conflict_type: str, *parts: str) -> str:
    return "|".join([conflict_type, *parts])


def _build_record(
    conflict_type: str,
    source_doc: dict[str, Any],
    target_doc: dict[str, Any] | None,
    summary: str,
    evidence: list[dict[str, Any]],
    *,
    source_version_id: str | None = None,
    target_version_id: str | None = None,
    source_section_id: str | None = None,
    target_section_id: str | None = None,
    contradictory: bool = False,
) -> dict[str, Any]:
    score, severity = _score(conflict_type, source_doc, target_doc, contradictory=contradictory)
    key_parts = [
        source_doc.get("doc_id", ""),
        target_doc.get("doc_id", "") if target_doc else "",
        source_version_id or "",
        target_version_id or "",
        source_section_id or "",
        target_section_id or "",
    ]
    return {
        "conflict_key": _conflict_key(conflict_type, *[str(part) for part in key_parts]),
        "conflict_type": conflict_type,
        "severity": severity,
        "score": score,
        "status": "open",
        "source_doc_id": str(source_doc.get("doc_id", "")),
        "source_doc_slug": str(source_doc.get("doc_slug", "")),
        "source_title_ar": str(source_doc.get("title_ar", "") or ""),
        "target_doc_id": str(target_doc.get("doc_id", "")) if target_doc else None,
        "target_doc_slug": str(target_doc.get("doc_slug", "")) if target_doc else None,
        "target_title_ar": str(target_doc.get("title_ar", "") or "") if target_doc else None,
        "source_version_id": source_version_id,
        "target_version_id": target_version_id,
        "source_section_id": source_section_id,
        "target_section_id": target_section_id,
        "summary": summary,
        "evidence": evidence,
        "detector_version": DETECTOR_VERSION,
    }


def collect_graph_state() -> dict[str, Any]:
    documents_query = f"""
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
      d.Document.status AS status,
      d.Document.status_normalized AS status_normalized,
      d.Document.legal_basis_text AS legal_basis_text,
      d.Document.primary_topic AS primary_topic,
      d.Document.primary_topic_ar AS primary_topic_ar
    LIMIT 10000;
    """
    versions_query = f"""
    USE {settings.nebula_space};
    MATCH (d:Document)-[:HAS_VERSION]->(v:Version)
    RETURN
      d.Document.doc_id AS doc_id,
      d.Document.doc_slug AS doc_slug,
      v.Version.version_id AS version_id,
      v.Version.doc_slug AS version_doc_slug,
      v.Version.version_number AS version_number,
      v.Version.version_type AS version_type,
      v.Version.effective_from AS effective_from,
      v.Version.effective_to AS effective_to,
      v.Version.is_current AS is_current,
      v.Version.amendment_doc_id AS amendment_doc_id
    LIMIT 20000;
    """
    sections_query = f"""
    USE {settings.nebula_space};
    MATCH (s:Section)
    RETURN
      s.Section.section_id AS section_id,
      s.Section.version_id AS version_id,
      s.Section.parent_section_id AS parent_section_id
    LIMIT 50000;
    """
    relationships_query = f"""
    USE {settings.nebula_space};
    MATCH (a:Document)-[e:{RELATIONSHIP_TYPES}]->(b:Document)
    RETURN
      a.Document.doc_id AS source_doc_id,
      a.Document.doc_slug AS source_doc_slug,
      a.Document.title_ar AS source_title_ar,
      b.Document.doc_id AS target_doc_id,
      b.Document.doc_slug AS target_doc_slug,
      b.Document.title_ar AS target_title_ar,
      type(e) AS edge_type
    LIMIT 50000;
    """

    pool = _connect_pool()
    try:
        session = _open_session(pool)
        try:
            return {
                "documents": _run_query(session, documents_query),
                "versions": _run_query(session, versions_query),
                "sections": _run_query(session, sections_query),
                "relationships": _run_query(session, relationships_query),
            }
        finally:
            with suppress(Exception):
                session.release()
    finally:
        with suppress(Exception):
            pool.close()


def build_conflicts() -> tuple[list[dict[str, Any]], dict[str, int]]:
    state = collect_graph_state()
    documents = state["documents"]
    versions = state["versions"]
    sections = state["sections"]
    relationships = state["relationships"]

    docs_by_id = {str(doc.get("doc_id", "")): doc for doc in documents if doc.get("doc_id")}
    versions_by_doc: dict[str, list[dict[str, Any]]] = defaultdict(list)
    sections_by_version: dict[str, list[dict[str, Any]]] = defaultdict(list)
    relations_by_pair: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    outgoing_by_type: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)

    for version in versions:
        versions_by_doc[str(version.get("doc_id", ""))].append(version)
    for section in sections:
        sections_by_version[str(section.get("version_id", ""))].append(section)
    for relation in relationships:
        pair = (str(relation.get("source_doc_id", "")), str(relation.get("target_doc_id", "")))
        relations_by_pair[pair].append(relation)
        outgoing_by_type[(pair[0], str(relation.get("edge_type", "")))].append(relation)

    conflicts: list[dict[str, Any]] = []

    identity_groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for doc in documents:
        key = (
            str(doc.get("doc_type", "")).strip(),
            str(doc.get("doc_number", "")).strip(),
            str(doc.get("issue_year", "")).strip(),
        )
        if all(key):
            identity_groups[key].append(doc)

    for docs in identity_groups.values():
        if len(docs) < 2:
            continue
        for left, right in itertools.combinations(sorted(docs, key=lambda item: str(item.get("doc_slug", ""))), 2):
            conflicts.append(
                _build_record(
                    "duplicate_identity",
                    left,
                    right,
                    "Multiple documents share the same legal identity tuple (type, number, issue year).",
                    [{"kind": "identity", "fields": ["doc_type", "doc_number", "issue_year"]}],
                )
            )

    for doc in documents:
        doc_id = str(doc.get("doc_id", ""))
        if doc.get("legal_basis_text") and not outgoing_by_type.get((doc_id, "BASED_ON")):
            conflicts.append(
                _build_record(
                    "missing_legal_basis_link",
                    doc,
                    None,
                    "Document has legal basis text but no BASED_ON graph edge.",
                    [{"kind": "metadata", "field": "legal_basis_text"}],
                )
            )

    for version in versions:
        version_id = str(version.get("version_id", ""))
        if not version_id:
            continue
        if len(sections_by_version.get(version_id, [])) == 0:
            source_doc = docs_by_id.get(str(version.get("doc_id", "")), {})
            if source_doc:
                conflicts.append(
                    _build_record(
                        "structural_orphan_version",
                        source_doc,
                        None,
                        "Version exists in the graph but has no linked sections.",
                        [{"kind": "version", "versionId": version_id}],
                        source_version_id=version_id,
                    )
                )

    for doc_id, doc_versions in versions_by_doc.items():
        if len(doc_versions) < 2:
            continue
        source_doc = docs_by_id.get(doc_id)
        if source_doc is None:
            continue
        current_versions = [version for version in doc_versions if str(version.get("is_current", "")).lower() in {"true", "1"}]
        if len(current_versions) > 1:
            for left, right in itertools.combinations(current_versions, 2):
                conflicts.append(
                    _build_record(
                        "version_overlap",
                        source_doc,
                        source_doc,
                        "Multiple document versions are marked as current at the same time.",
                        [{"kind": "version", "versionIds": [left.get("version_id"), right.get("version_id")]}],
                        source_version_id=str(left.get("version_id", "")),
                        target_version_id=str(right.get("version_id", "")),
                    )
                )

        dated_versions = sorted(doc_versions, key=lambda item: str(item.get("effective_from", "")))
        for left, right in itertools.combinations(dated_versions, 2):
            left_start = _parse_date(left.get("effective_from"))
            left_end = _parse_date(left.get("effective_to")) or date.max
            right_start = _parse_date(right.get("effective_from"))
            right_end = _parse_date(right.get("effective_to")) or date.max
            if left_start and right_start and left_start <= right_end and right_start <= left_end:
                conflicts.append(
                    _build_record(
                        "version_overlap",
                        source_doc,
                        source_doc,
                        "Document versions have overlapping effective windows.",
                        [{"kind": "version-window", "left": left, "right": right}],
                        source_version_id=str(left.get("version_id", "")),
                        target_version_id=str(right.get("version_id", "")),
                    )
                )

    contradictory_pairs = [
        {"AMENDS", "REPEALS"},
        {"SUPERSEDES", "SUPPLEMENTS"},
        {"REPEALS", "REFERS_TO"},
    ]
    circular_edges = {"AMENDS", "REPEALS", "SUPERSEDES"}

    for (source_id, target_id), relation_rows in relations_by_pair.items():
        source_doc = docs_by_id.get(source_id)
        target_doc = docs_by_id.get(target_id)
        if not source_doc or not target_doc:
            continue

        edge_types = {str(row.get("edge_type", "")) for row in relation_rows}
        for contradictory_set in contradictory_pairs:
            if contradictory_set.issubset(edge_types):
                conflicts.append(
                    _build_record(
                        "contradictory_relation_pair",
                        source_doc,
                        target_doc,
                        "The same source-target pair carries contradictory legal relation types.",
                        [{"kind": "edge-set", "edgeTypes": sorted(edge_types)}],
                        contradictory=True,
                    )
                )
                break

        reverse_edge_types = {
            str(row.get("edge_type", ""))
            for row in relations_by_pair.get((target_id, source_id), [])
        }
        if edge_types.intersection(circular_edges) and reverse_edge_types.intersection(circular_edges):
            conflicts.append(
                _build_record(
                    "circular_relation",
                    source_doc,
                    target_doc,
                    "Two documents point to each other through amendment, repeal, or supersession relations.",
                    [
                        {"kind": "edge-set", "edgeTypes": sorted(edge_types.intersection(circular_edges))},
                        {"kind": "reverse-edge-set", "edgeTypes": sorted(reverse_edge_types.intersection(circular_edges))},
                    ],
                )
            )

        if edge_types.intersection({"REPEALS", "SUPERSEDES"}) and (
            _normalize_status(source_doc.get("status_normalized")) == "active"
            or _normalize_status(target_doc.get("status_normalized")) == "active"
        ):
            conflicts.append(
                _build_record(
                    "supersession_overlap",
                    source_doc,
                    target_doc,
                    "Supersession or repeal link exists between documents that still appear active/current.",
                    [{"kind": "edge-set", "edgeTypes": sorted(edge_types.intersection({'REPEALS', 'SUPERSEDES'}))}],
                )
            )

        target_has_versions = bool(versions_by_doc.get(target_id))
        if not target_has_versions and not (target_doc.get("title_ar") or target_doc.get("title_en")):
            conflicts.append(
                _build_record(
                    "orphan_reference_target",
                    source_doc,
                    target_doc,
                    "Relationship points to a placeholder target document that has not been fully ingested.",
                    [{"kind": "edge-set", "edgeTypes": sorted(edge_types)}],
                )
            )

    deduped: dict[str, dict[str, Any]] = {}
    for conflict in conflicts:
        deduped.setdefault(str(conflict["conflict_key"]), conflict)

    return list(deduped.values()), {
        "documents": len(documents),
        "versions": len(versions),
        "sections": len(sections),
        "relationships": len(relationships),
    }
