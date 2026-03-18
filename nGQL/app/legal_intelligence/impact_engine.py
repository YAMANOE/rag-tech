from __future__ import annotations

import math
import re
from collections import defaultdict, deque
from datetime import date
from typing import Any

from app.conflicts.engine import collect_graph_state


EDGE_STRENGTH = {
    "AMENDS": 1.00,
    "REPEALS": 1.00,
    "SUPERSEDES": 0.95,
    "IMPLEMENTS": 0.75,
    "SUPPLEMENTS": 0.65,
    "BASED_ON": 0.60,
    "REFERS_TO": 0.55,
}

EXPLICIT_IMPACT_EDGES = {"AMENDS", "REPEALS", "SUPERSEDES", "REFERS_TO"}
SECTOR_SPLIT = re.compile(r"[\s,،/|]+")


def _normalize(text: str) -> str:
    lowered = text.lower()
    lowered = re.sub(r"[\u064b-\u065f]", "", lowered)
    lowered = re.sub(r"[^\w\u0600-\u06ff]+", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()


def _tokenize(text: str) -> set[str]:
    return {token for token in _normalize(text).split(" ") if len(token) >= 2}


def _to_date(value: str | None) -> date | None:
    if not value:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def _safe_div(numerator: float, denominator: float) -> float:
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def _infer_sectors(doc: dict[str, Any]) -> list[str]:
    candidates = [
        str(doc.get("primary_topic_ar", "")).strip(),
        str(doc.get("primary_topic", "")).strip(),
        str(doc.get("doc_type", "")).strip(),
    ]
    sectors: list[str] = []
    for candidate in candidates:
        if not candidate:
            continue
        for item in SECTOR_SPLIT.split(candidate):
            token = item.strip()
            if token and token not in sectors:
                sectors.append(token)
    return sectors[:4]


def _infer_stakeholders(doc: dict[str, Any]) -> list[str]:
    explicit_keys = ("stakeholders", "obligated_parties", "responsible_entities")
    for key in explicit_keys:
        value = doc.get(key)
        if isinstance(value, list):
            cleaned = [str(item).strip() for item in value if str(item).strip()]
            if cleaned:
                return cleaned[:8]
        if isinstance(value, str):
            cleaned = [item.strip() for item in SECTOR_SPLIT.split(value) if item.strip()]
            if cleaned:
                return cleaned[:8]
    return []


def _resolve_severity(score: float, impact_type: str) -> str:
    if score >= 0.75:
        return "critical"
    if score >= 0.50:
        return "major"
    if impact_type == "direct":
        return "major"
    return "minor"


def _resolve_recommendation(severity: str, confidence: float) -> str:
    if severity == "critical":
        return "Immediate legal review by sector regulator and legislative drafting committee."
    if severity == "major" and confidence < 0.55:
        return "Manual legal review recommended due to moderate confidence."
    if severity == "major":
        return "Prioritize legal policy review and cross-law consistency check."
    if confidence < 0.45:
        return "Keep as watchlist item; requires legal analyst validation."
    return "Monitor impact and reassess when new amendments are ingested."


def _build_graph_state(
    source_doc_slug: str,
    *,
    as_of_date: date | None,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]], dict[str, set[str]], dict[str, set[str]]]:
    state = collect_graph_state()
    documents = state.get("documents", [])
    versions = state.get("versions", [])
    relationships = state.get("relationships", [])

    docs_by_id: dict[str, dict[str, Any]] = {}
    id_by_slug: dict[str, str] = {}
    for doc in documents:
        doc_id = str(doc.get("doc_id", "")).strip()
        doc_slug = str(doc.get("doc_slug", "")).strip()
        if not doc_id or not doc_slug:
            continue
        docs_by_id[doc_id] = doc
        id_by_slug[doc_slug] = doc_id

    # Rehydrate minimal version validity for as-of filtering.
    validity_by_doc: dict[str, list[tuple[date | None, date | None]]] = defaultdict(list)
    for version in versions:
        version_doc_slug = str(version.get("version_doc_slug", "") or version.get("doc_slug", "")).strip()
        if not version_doc_slug:
            continue
        validity_by_doc[version_doc_slug].append(
            (
                _to_date(str(version.get("effective_from", ""))),
                _to_date(str(version.get("effective_to", ""))),
            )
        )

    if as_of_date is not None:
        filtered: list[dict[str, Any]] = []
        for relation in relationships:
            source_slug = str(relation.get("source_doc_slug", "")).strip()
            target_slug = str(relation.get("target_doc_slug", "")).strip()
            windows = validity_by_doc.get(source_slug, [])
            if not windows:
                filtered.append(relation)
                continue
            active = False
            for valid_from, valid_to in windows:
                starts_ok = valid_from is None or valid_from <= as_of_date
                ends_ok = valid_to is None or valid_to >= as_of_date
                if starts_ok and ends_ok:
                    active = True
                    break
            if active or source_slug == source_doc_slug or target_slug == source_doc_slug:
                filtered.append(relation)
        relationships = filtered

    adjacency: dict[str, set[str]] = defaultdict(set)
    reverse_adjacency: dict[str, set[str]] = defaultdict(set)
    for relation in relationships:
        source_id = str(relation.get("source_doc_id", "")).strip()
        target_id = str(relation.get("target_doc_id", "")).strip()
        if not source_id or not target_id:
            continue
        adjacency[source_id].add(target_id)
        reverse_adjacency[target_id].add(source_id)

    return docs_by_id, id_by_slug, relationships, adjacency, reverse_adjacency


def _score_path(
    *,
    source_doc: dict[str, Any],
    target_doc: dict[str, Any],
    top_edge_strength: float,
    path_score: float,
    depth: int,
    in_conflict_set: bool,
    in_reference_set: bool,
    centrality: float,
) -> tuple[float, dict[str, float]]:
    source_tokens = _tokenize(
        " ".join(
            [
                str(source_doc.get("title_ar", "")),
                str(source_doc.get("title_en", "")),
                str(source_doc.get("primary_topic", "")),
                str(source_doc.get("primary_topic_ar", "")),
            ]
        )
    )
    target_tokens = _tokenize(
        " ".join(
            [
                str(target_doc.get("title_ar", "")),
                str(target_doc.get("title_en", "")),
                str(target_doc.get("primary_topic", "")),
                str(target_doc.get("primary_topic_ar", "")),
            ]
        )
    )
    overlap = _safe_div(float(len(source_tokens.intersection(target_tokens))), float(max(1, len(source_tokens.union(target_tokens)))))
    overlap = min(1.0, overlap * 1.4)

    conflict_signal = 1.0 if in_conflict_set else (0.65 if in_reference_set else 0.15)

    # Mandatory weighted scoring model from the implementation plan.
    score = (
        top_edge_strength * 0.45
        + centrality * 0.20
        + overlap * 0.20
        + conflict_signal * 0.15
    )
    depth_penalty = {0: 1.0, 1: 0.75, 2: 0.55, 3: 0.40}.get(depth, max(0.25, 0.40 - (0.05 * (depth - 3))))
    score = min(1.0, score * depth_penalty * max(0.45, path_score))

    components = {
        "edge_strength": round(top_edge_strength, 4),
        "dependency_centrality": round(centrality, 4),
        "text_overlap": round(overlap, 4),
        "conflict_signal": round(conflict_signal, 4),
        "path_score": round(path_score, 4),
        "depth_penalty": round(depth_penalty, 4),
    }
    return score, components


def build_amendment_impact_analysis(
    source_doc_slug: str,
    *,
    as_of_date: str | None = None,
    max_depth: int = 3,
    include_speculative: bool = True,
    open_conflict_pairs: set[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    normalized_slug = source_doc_slug.strip()
    if not normalized_slug:
        raise ValueError("source_doc_slug is required.")

    as_of = _to_date(as_of_date)
    max_depth = max(1, min(5, int(max_depth)))
    open_pairs = open_conflict_pairs or set()

    docs_by_id, id_by_slug, relationships, adjacency, reverse_adjacency = _build_graph_state(
        normalized_slug,
        as_of_date=as_of,
    )
    source_doc_id = id_by_slug.get(normalized_slug)
    if source_doc_id is None:
        raise ValueError(f"Unknown doc slug: {normalized_slug}")

    source_doc = docs_by_id[source_doc_id]
    relation_index: dict[tuple[str, str], list[str]] = defaultdict(list)
    for relation in relationships:
        source_id = str(relation.get("source_doc_id", "")).strip()
        target_id = str(relation.get("target_doc_id", "")).strip()
        edge_type = str(relation.get("edge_type", "")).strip().upper()
        if source_id and target_id and edge_type:
            relation_index[(source_id, target_id)].append(edge_type)

    max_degree = max(
        1,
        max(
            (
                len(adjacency.get(doc_id, set())) + len(reverse_adjacency.get(doc_id, set()))
                for doc_id in docs_by_id
            ),
            default=1,
        ),
    )

    queue: deque[dict[str, Any]] = deque(
        [
            {
                "doc_id": source_doc_id,
                "depth": 0,
                "path_score": 1.0,
                "path_edges": [],
            }
        ]
    )
    best_path_score: dict[str, float] = {source_doc_id: 1.0}
    discovered: list[dict[str, Any]] = []

    while queue:
        current = queue.popleft()
        current_doc_id = str(current["doc_id"])
        current_depth = int(current["depth"])
        current_score = float(current["path_score"])
        if current_depth >= max_depth:
            continue

        outgoing = list(adjacency.get(current_doc_id, set()))
        incoming = list(reverse_adjacency.get(current_doc_id, set()))
        neighbors: list[tuple[str, str, float, bool]] = []
        for target_id in outgoing:
            edge_types = relation_index.get((current_doc_id, target_id), ["REFERS_TO"])
            edge_type = edge_types[0]
            neighbors.append((target_id, edge_type, EDGE_STRENGTH.get(edge_type, 0.5), False))
        for source_id in incoming:
            edge_types = relation_index.get((source_id, current_doc_id), ["REFERS_TO"])
            edge_type = edge_types[0]
            neighbors.append((source_id, f"REVERSE_{edge_type}", max(0.25, EDGE_STRENGTH.get(edge_type, 0.5) * 0.55), True))

        for neighbor_id, edge_type, edge_weight, is_reverse in neighbors:
            if neighbor_id == source_doc_id:
                continue

            next_depth = current_depth + 1
            next_score = current_score * edge_weight
            if next_score < 0.12:
                continue

            existing = best_path_score.get(neighbor_id, 0.0)
            if next_score <= existing + 0.03:
                continue
            best_path_score[neighbor_id] = next_score

            path_edges = list(current["path_edges"])
            path_edges.append(
                {
                    "from_doc_id": current_doc_id,
                    "to_doc_id": neighbor_id,
                    "edge_type": edge_type,
                    "edge_weight": round(edge_weight, 4),
                    "is_reverse": is_reverse,
                }
            )
            queue.append(
                {
                    "doc_id": neighbor_id,
                    "depth": next_depth,
                    "path_score": next_score,
                    "path_edges": path_edges,
                }
            )
            discovered.append(
                {
                    "doc_id": neighbor_id,
                    "depth": next_depth,
                    "path_score": next_score,
                    "path_edges": path_edges,
                }
            )

    impacts: list[dict[str, Any]] = []
    dedup: dict[str, dict[str, Any]] = {}
    reference_pairs = {
        (str(item.get("source_doc_slug", "")), str(item.get("target_doc_slug", "")))
        for item in relationships
    }
    source_slug = str(source_doc.get("doc_slug", normalized_slug))

    for item in discovered:
        target_doc_id = str(item.get("doc_id", ""))
        target_doc = docs_by_id.get(target_doc_id)
        if target_doc is None:
            continue
        target_slug = str(target_doc.get("doc_slug", "")).strip()
        if not target_slug:
            continue
        path_edges = list(item.get("path_edges", []))
        if not path_edges:
            continue
        first_edge = str(path_edges[0].get("edge_type", ""))
        first_edge_base = first_edge.replace("REVERSE_", "")
        depth = int(item.get("depth", 1))
        path_score = float(item.get("path_score", 0.0))
        top_edge_strength = float(path_edges[0].get("edge_weight", 0.0))

        if depth == 1 and first_edge_base in EXPLICIT_IMPACT_EDGES:
            impact_type = "direct"
        elif depth >= 2 and path_score >= 0.32:
            impact_type = "indirect"
        else:
            impact_type = "speculative"
        if impact_type == "speculative" and not include_speculative:
            continue

        in_conflict = (source_slug, target_slug) in open_pairs or (target_slug, source_slug) in open_pairs
        in_reference = (source_slug, target_slug) in reference_pairs or (target_slug, source_slug) in reference_pairs

        degree = float(len(adjacency.get(target_doc_id, set())) + len(reverse_adjacency.get(target_doc_id, set())))
        centrality = min(1.0, _safe_div(degree, float(max_degree)))
        impact_score, components = _score_path(
            source_doc=source_doc,
            target_doc=target_doc,
            top_edge_strength=top_edge_strength,
            path_score=path_score,
            depth=depth,
            in_conflict_set=in_conflict,
            in_reference_set=in_reference,
            centrality=centrality,
        )
        severity = _resolve_severity(impact_score, impact_type)

        confidence = min(
            1.0,
            max(
                0.05,
                0.55 * (1.0 if first_edge_base in EXPLICIT_IMPACT_EDGES else 0.7)
                + 0.30 * components["path_score"]
                + 0.15 * components["dependency_centrality"],
            ),
        )

        reasoning_text = (
            f"Impact inferred from {depth} hop(s) starting with edge '{first_edge_base}'. "
            f"Computed score={impact_score:.3f} using edge strength, graph centrality, topic overlap, and conflict signal."
        )
        evidence_refs = [
            {
                "kind": "graph_path",
                "source_doc_slug": source_slug,
                "target_doc_slug": target_slug,
                "depth": depth,
                "edges": path_edges,
            },
            {
                "kind": "score_components",
                "components": components,
            },
        ]

        row = {
            "target_doc_slug": target_slug,
            "target_section_id": None,
            "impact_type": impact_type,
            "severity": severity,
            "impact_score": round(float(impact_score), 4),
            "confidence": round(float(confidence), 4),
            "affected_sectors": _infer_sectors(target_doc),
            "stakeholders": _infer_stakeholders(target_doc),
            "reasoning_text": reasoning_text,
            "evidence_refs": evidence_refs,
            "review_recommendation": _resolve_recommendation(severity, confidence),
            "score_components": components,
            "depth": depth,
            "edge_type": first_edge_base,
        }
        existing = dedup.get(target_slug)
        if existing is None or float(row["impact_score"]) > float(existing["impact_score"]):
            dedup[target_slug] = row

    impacts = sorted(dedup.values(), key=lambda value: (float(value["impact_score"]), float(value["confidence"])), reverse=True)
    if not include_speculative:
        impacts = [item for item in impacts if item["impact_type"] != "speculative"]

    direct_count = sum(1 for item in impacts if item["impact_type"] == "direct")
    indirect_count = sum(1 for item in impacts if item["impact_type"] == "indirect")
    speculative_count = sum(1 for item in impacts if item["impact_type"] == "speculative")
    overall_confidence = round(
        _safe_div(sum(float(item["confidence"]) for item in impacts), float(len(impacts) or 1)),
        4,
    )

    graph_nodes = {
        source_slug: {
            "id": source_slug,
            "type": "source_law",
            "label": str(source_doc.get("title_ar") or source_slug),
            "meta": {"doc_slug": source_slug},
        }
    }
    graph_edges: list[dict[str, Any]] = []
    for item in impacts:
        target_slug = str(item["target_doc_slug"])
        graph_nodes.setdefault(
            target_slug,
            {
                "id": target_slug,
                "type": "affected_law",
                "label": target_slug,
                "meta": {
                    "impact_type": item["impact_type"],
                    "severity": item["severity"],
                    "score": item["impact_score"],
                },
            },
        )
        graph_edges.append(
            {
                "source": source_slug,
                "target": target_slug,
                "edge_type": str(item["edge_type"]),
                "weight": float(item["impact_score"]),
                "evidence_ref": {
                    "depth": item["depth"],
                    "impact_type": item["impact_type"],
                },
            }
        )

    summary_text = (
        f"Analyzed amendment impact for '{source_slug}'. "
        f"Detected {len(impacts)} impacted laws ({direct_count} direct, {indirect_count} indirect, {speculative_count} speculative)."
        if impacts
        else f"No verified impact evidence was found for '{source_slug}' in current graph relationships."
    )
    missing_data: list[str] = []
    if not relationships:
        missing_data.append("No law-to-law relationships available in graph state.")
    if not discovered:
        missing_data.append("No propagation paths were discovered from source law.")
    if not impacts:
        missing_data.append("No impacted laws met deterministic scoring thresholds.")

    return {
        "source_doc_slug": source_slug,
        "as_of_date": as_of.isoformat() if as_of else None,
        "max_depth": max_depth,
        "include_speculative": include_speculative,
        "summary": {
            "text": summary_text,
            "total_impacts": len(impacts),
            "direct_impacts": direct_count,
            "indirect_impacts": indirect_count,
            "speculative_impacts": speculative_count,
            "verified_data_available": bool(impacts),
        },
        "diagnostics": {
            "missing_data": missing_data,
            "documents_scanned": len(docs_by_id),
            "relationships_scanned": len(relationships),
            "paths_evaluated": len(discovered),
        },
        "impacts": impacts,
        "graph": {
            "nodes": list(graph_nodes.values()),
            "edges": graph_edges,
        },
        "confidence": {
            "overall": overall_confidence,
            "components": {
                "coverage": round(min(1.0, _safe_div(float(len(impacts)), 8.0)), 4),
                "average_impact_confidence": overall_confidence,
                "max_impact_score": round(max((float(item["impact_score"]) for item in impacts), default=0.0), 4),
            },
        },
        "explainability": {
            "trace_id": None,
            "rules_applied": [
                {"rule": "impact_propagation_depth_decay", "params": {"d0": 1.0, "d1": 0.75, "d2": 0.55, "d3": 0.40}},
                {"rule": "impact_score_weighting", "params": {"edge_strength": 0.45, "dependency_centrality": 0.20, "text_overlap": 0.20, "conflict_signal": 0.15}},
                {"rule": "impact_type_classification", "params": {"direct_edges": sorted(EXPLICIT_IMPACT_EDGES)}},
            ],
            "model_steps": [],
            "inference_vs_explicit": {
                "explicit_edges_ratio": round(
                    _safe_div(
                        float(sum(1 for item in impacts if str(item["edge_type"]) in EXPLICIT_IMPACT_EDGES)),
                        float(len(impacts) or 1),
                    ),
                    4,
                ),
                "speculative_count": speculative_count,
            },
        },
        "metrics": {
            "documents_scanned": len(docs_by_id),
            "relationships_scanned": len(relationships),
            "paths_evaluated": len(discovered),
        },
    }
