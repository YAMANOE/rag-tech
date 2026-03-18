from __future__ import annotations

import difflib
from datetime import date
from typing import Any

from app.conflicts.engine import collect_graph_state
from app.nebula.retrieval import get_document_sections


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


def _version_sort_key(version: dict[str, Any]) -> tuple[int, date]:
    number_raw = str(version.get("version_number", "")).strip()
    try:
        number = int(number_raw)
    except ValueError:
        number = 10**9
    return number, _to_date(str(version.get("effective_from", ""))) or date.min


LEGAL_EDGE_EVENT_TYPES: dict[str, str] = {
    "AMENDS": "amendment",
    "REPEALS": "repeal",
    "SUPERSEDES": "replacement",
    "IMPLEMENTS": "implementation",
    "SUPPLEMENTS": "supplement",
    "BASED_ON": "legal_basis_link",
    "REFERS_TO": "cross_reference",
}

ACTIVE_STATUSES = {"active", "in_force", "effective", "published"}


def _event_label(event_type: str) -> str:
    labels = {
        "enactment": "Enactment",
        "publication": "Official Publication",
        "effectivity_start": "Effective Date Started",
        "version_effective_start": "Version Became Effective",
        "version_effective_end": "Version Ended",
        "amendment": "Amendment Relationship",
        "repeal": "Repeal Relationship",
        "replacement": "Replacement/Supersession",
        "implementation": "Implementation Relationship",
        "supplement": "Supplementary Relationship",
        "legal_basis_link": "Legal Basis Relationship",
        "cross_reference": "Cross-reference Relationship",
    }
    return labels.get(event_type, "Recorded Legal Event")


def build_law_timeline(doc_slug: str) -> dict[str, Any]:
    state = collect_graph_state()
    documents = state.get("documents", [])
    versions = state.get("versions", [])
    relationships = state.get("relationships", [])

    docs_by_slug = {
        str(doc.get("doc_slug", "")).strip(): doc
        for doc in documents
        if str(doc.get("doc_slug", "")).strip()
    }
    target_doc = docs_by_slug.get(doc_slug)
    if target_doc is None:
        raise ValueError(f"Unknown doc slug: {doc_slug}")

    doc_id = str(target_doc.get("doc_id", ""))
    doc_versions = [version for version in versions if str(version.get("doc_id", "")) == doc_id]
    doc_versions.sort(key=_version_sort_key)

    events: list[dict[str, Any]] = []
    publication_date = _to_date(str(target_doc.get("publication_date", "")))
    effective_date = _to_date(str(target_doc.get("effective_date", "")))
    if publication_date:
        events.append(
            {
                "event_type": "publication",
                "event_label": _event_label("publication"),
                "event_date": publication_date.isoformat(),
                "affected_doc_slug": doc_slug,
                "affected_doc_title_ar": str(target_doc.get("title_ar", "")),
                "relationship_to_main": "main_law",
                "description": "The law was published in the official gazette.",
            }
        )
    if effective_date:
        events.append(
            {
                "event_type": "effectivity_start",
                "event_label": _event_label("effectivity_start"),
                "event_date": effective_date.isoformat(),
                "affected_doc_slug": doc_slug,
                "affected_doc_title_ar": str(target_doc.get("title_ar", "")),
                "relationship_to_main": "main_law",
                "description": "The law became effective.",
            }
        )

    for version in doc_versions:
        event_from = _to_date(str(version.get("effective_from", "")))
        event_to = _to_date(str(version.get("effective_to", "")))
        if event_from:
            events.append(
                {
                    "event_type": "version_effective_start",
                    "event_label": _event_label("version_effective_start"),
                    "event_date": event_from.isoformat(),
                    "affected_doc_slug": doc_slug,
                    "affected_doc_title_ar": str(target_doc.get("title_ar", "")),
                    "relationship_to_main": "main_law",
                    "description": (
                        f"Version {str(version.get('version_number', '') or '?')} "
                        f"({str(version.get('version_type', '') or 'unknown')}) became effective."
                    ),
                    "meta": {
                        "version_id": str(version.get("version_id", "")),
                        "version_number": str(version.get("version_number", "")),
                        "version_type": str(version.get("version_type", "")),
                    },
                }
            )
        if event_to:
            events.append(
                {
                    "event_type": "version_effective_end",
                    "event_label": _event_label("version_effective_end"),
                    "event_date": event_to.isoformat(),
                    "affected_doc_slug": doc_slug,
                    "affected_doc_title_ar": str(target_doc.get("title_ar", "")),
                    "relationship_to_main": "main_law",
                    "description": f"Version {str(version.get('version_number', '') or '?')} ended.",
                    "meta": {
                        "version_id": str(version.get("version_id", "")),
                        "version_number": str(version.get("version_number", "")),
                    },
                }
            )

    related_laws_map: dict[str, dict[str, Any]] = {}
    for relation in relationships:
        source_slug = str(relation.get("source_doc_slug", ""))
        target_slug = str(relation.get("target_doc_slug", ""))
        if source_slug != doc_slug and target_slug != doc_slug:
            continue
        edge_type = str(relation.get("edge_type", "")).upper()
        if not edge_type:
            continue
        counterpart = target_slug if source_slug == doc_slug else source_slug
        counterpart_doc = docs_by_slug.get(counterpart, {})
        relationship_to_main = "outgoing" if source_slug == doc_slug else "incoming"
        related_entry = related_laws_map.setdefault(
            counterpart,
            {
                "doc_slug": counterpart,
                "title_ar": str(counterpart_doc.get("title_ar", "")),
                "title_en": str(counterpart_doc.get("title_en", "")),
                "relation_types": [],
                "first_known_date": str(counterpart_doc.get("publication_date", "")) or None,
                "relationship_to_main": relationship_to_main,
            },
        )
        relation_types = related_entry["relation_types"]
        if edge_type not in relation_types:
            relation_types.append(edge_type)

        inferred_date = _to_date(str(counterpart_doc.get("publication_date", "")))
        event_type = LEGAL_EDGE_EVENT_TYPES.get(edge_type, "cross_reference")
        events.append(
            {
                "event_type": event_type,
                "event_label": _event_label(event_type),
                "event_date": inferred_date.isoformat() if inferred_date else None,
                "affected_doc_slug": counterpart,
                "affected_doc_title_ar": str(counterpart_doc.get("title_ar", "")),
                "affected_doc_title_en": str(counterpart_doc.get("title_en", "")),
                "relationship_to_main": relationship_to_main,
                "description": f"{edge_type} relation with {counterpart}.",
                "meta": {
                    "counterpart_doc_slug": counterpart,
                    "counterpart_doc_id": str(counterpart_doc.get("doc_id", "")),
                    "direction": relationship_to_main,
                    "edge_type": edge_type,
                },
            }
        )

    dedup: dict[str, dict[str, Any]] = {}
    for row in events:
        key = "|".join(
            [
                str(row.get("event_type", "")),
                str(row.get("event_date", "")),
                str(row.get("affected_doc_slug", "")),
                str(row.get("meta", {}).get("version_id", "")),
                str(row.get("meta", {}).get("edge_type", "")),
            ]
        )
        if key not in dedup:
            dedup[key] = row

    normalized_events = list(dedup.values())
    normalized_events.sort(key=lambda row: row.get("event_date") or "9999-12-31")
    for index, row in enumerate(normalized_events, start=1):
        row["sequence"] = index

    status_raw = str(target_doc.get("status_normalized", "")).strip().lower()
    has_repeal_link = any("REPEALS" in row.get("relation_types", []) for row in related_laws_map.values())
    has_replacement_link = any(
        "SUPERSEDES" in row.get("relation_types", []) or "AMENDS" in row.get("relation_types", [])
        for row in related_laws_map.values()
    )
    if "repeal" in status_raw or has_repeal_link:
        effective_status = "repealed"
    elif "supersed" in status_raw or has_replacement_link:
        effective_status = "amended_or_replaced"
    elif status_raw in ACTIVE_STATUSES or not status_raw:
        effective_status = "active"
    elif "draft" in status_raw:
        effective_status = "draft"
    else:
        effective_status = "unclear"

    return {
        "doc_slug": doc_slug,
        "doc_id": str(target_doc.get("doc_id", "")),
        "title_ar": str(target_doc.get("title_ar", "")),
        "title_en": str(target_doc.get("title_en", "")),
        "versions": [
            {
                "version_id": str(version.get("version_id", "")),
                "version_number": str(version.get("version_number", "")),
                "version_type": str(version.get("version_type", "")),
                "effective_from": str(version.get("effective_from", "")),
                "effective_to": str(version.get("effective_to", "")),
                "is_current": str(version.get("is_current", "")).lower() in {"true", "1"},
                "amendment_doc_id": str(version.get("amendment_doc_id", "")),
            }
            for version in doc_versions
        ],
        "events": normalized_events,
        "summary": {
            "version_count": len(doc_versions),
            "recorded_legal_event_count": len(normalized_events),
            "related_laws_count": len(related_laws_map),
            "law_issuance_date": publication_date.isoformat() if publication_date else None,
            "effective_status": effective_status,
            "status_source": status_raw or "inferred_from_relationships",
        },
        "related_laws": sorted(related_laws_map.values(), key=lambda row: row.get("doc_slug", "")),
        "diagnostics": {
            "missing_data": [
                *([] if doc_versions else ["No version history records were found for this law."]),
                *([] if normalized_events else ["No legal timeline events were materialized."]),
            ],
            "events_materialized": len(normalized_events),
            "versions_found": len(doc_versions),
        },
    }


def resolve_as_of_version(doc_slug: str, as_of: str) -> dict[str, Any]:
    timeline = build_law_timeline(doc_slug)
    target_date = _to_date(as_of)
    if target_date is None:
        raise ValueError("Invalid as_of date. Expected YYYY-MM-DD.")

    chosen: dict[str, Any] | None = None
    for version in timeline["versions"]:
        from_date = _to_date(str(version.get("effective_from", "")))
        to_date = _to_date(str(version.get("effective_to", "")))
        starts_ok = from_date is None or from_date <= target_date
        ends_ok = to_date is None or to_date >= target_date
        if starts_ok and ends_ok:
            chosen = version
            break
    if chosen is None and timeline["versions"]:
        chosen = timeline["versions"][-1]

    return {
        "doc_slug": doc_slug,
        "as_of_date": target_date.isoformat(),
        "active_version": chosen,
        "confidence": {
            "overall": 0.95 if chosen else 0.35,
            "components": {
                "temporal_alignment": 1.0 if chosen else 0.0,
                "version_coverage": min(1.0, len(timeline["versions"]) / 3.0),
            },
        },
    }


async def build_version_diff(
    *,
    doc_slug: str,
    from_version_id: str,
    to_version_id: str,
    context_lines: int = 2,
) -> dict[str, Any]:
    detail = await get_document_sections(doc_slug)
    if detail is None:
        raise ValueError(f"Unknown doc slug: {doc_slug}")

    sections = list(detail.get("sections", []))
    from_text = "\n".join(
        str(section.get("raw_text", ""))
        for section in sections
        if str(section.get("version_id", "")) == from_version_id
    )
    to_text = "\n".join(
        str(section.get("raw_text", ""))
        for section in sections
        if str(section.get("version_id", "")) == to_version_id
    )

    if not from_text and not to_text:
        raise ValueError("No verified version text found for the requested version ids.")

    from_sections = [
        section
        for section in sections
        if str(section.get("version_id", "")) == from_version_id
    ]
    to_sections = [
        section
        for section in sections
        if str(section.get("version_id", "")) == to_version_id
    ]

    def _section_key(section: dict[str, Any]) -> str:
        return (
            str(section.get("section_number", "")).strip()
            or str(section.get("section_label", "")).strip()
            or str(section.get("section_id", "")).strip()
        )

    def _section_text(section: dict[str, Any]) -> str:
        return str(section.get("raw_text", "") or section.get("normalized_text", "")).strip()

    from_map = {_section_key(section): section for section in from_sections if _section_key(section)}
    to_map = {_section_key(section): section for section in to_sections if _section_key(section)}

    article_changes: list[dict[str, Any]] = []
    for key in sorted(set(from_map.keys()) | set(to_map.keys())):
        left = from_map.get(key)
        right = to_map.get(key)
        if left is None and right is not None:
            article_changes.append(
                {
                    "section_key": key,
                    "change_type": "added",
                    "section_label": str(right.get("section_label", "")),
                    "before_excerpt": "",
                    "after_excerpt": _section_text(right)[:320],
                }
            )
            continue
        if right is None and left is not None:
            article_changes.append(
                {
                    "section_key": key,
                    "change_type": "removed",
                    "section_label": str(left.get("section_label", "")),
                    "before_excerpt": _section_text(left)[:320],
                    "after_excerpt": "",
                }
            )
            continue
        if left is None or right is None:
            continue
        left_text = _section_text(left)
        right_text = _section_text(right)
        if left_text != right_text:
            article_changes.append(
                {
                    "section_key": key,
                    "change_type": "modified",
                    "section_label": str(right.get("section_label", "") or left.get("section_label", "")),
                    "before_excerpt": left_text[:320],
                    "after_excerpt": right_text[:320],
                }
            )

    diff_lines = list(
        difflib.unified_diff(
            from_text.splitlines(),
            to_text.splitlines(),
            fromfile=from_version_id,
            tofile=to_version_id,
            lineterm="",
            n=max(0, context_lines),
        )
    )
    return {
        "doc_slug": doc_slug,
        "from_version_id": from_version_id,
        "to_version_id": to_version_id,
        "diff": diff_lines,
        "has_changes": any(line.startswith(("+", "-")) and not line.startswith(("+++", "---")) for line in diff_lines),
        "article_changes": article_changes,
        "change_summary": {
            "total_article_changes": len(article_changes),
            "added_articles": sum(1 for row in article_changes if row.get("change_type") == "added"),
            "removed_articles": sum(1 for row in article_changes if row.get("change_type") == "removed"),
            "modified_articles": sum(1 for row in article_changes if row.get("change_type") == "modified"),
        },
        "diagnostics": {
            "from_version_sections": len(from_sections),
            "to_version_sections": len(to_sections),
            "missing_data": []
            if from_sections or to_sections
            else ["No section-level records were found for both selected versions."],
        },
    }
