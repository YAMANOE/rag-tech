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


def build_law_timeline(doc_slug: str) -> dict[str, Any]:
    state = collect_graph_state()
    documents = state.get("documents", [])
    versions = state.get("versions", [])
    relationships = state.get("relationships", [])

    target_doc = next((doc for doc in documents if str(doc.get("doc_slug", "")).strip() == doc_slug), None)
    if target_doc is None:
        raise ValueError(f"Unknown doc slug: {doc_slug}")

    doc_id = str(target_doc.get("doc_id", ""))
    doc_versions = [version for version in versions if str(version.get("doc_id", "")) == doc_id]
    doc_versions.sort(key=_version_sort_key)

    events: list[dict[str, Any]] = []
    publication_date = _to_date(str(target_doc.get("publication_date", "")))
    effective_date = _to_date(str(target_doc.get("effective_date", "")))
    if publication_date:
        events.append({"event_type": "published", "event_date": publication_date.isoformat(), "meta": {}})
    if effective_date:
        events.append({"event_type": "effective", "event_date": effective_date.isoformat(), "meta": {}})

    for version in doc_versions:
        event_from = _to_date(str(version.get("effective_from", "")))
        event_to = _to_date(str(version.get("effective_to", "")))
        if event_from:
            events.append(
                {
                    "event_type": "version_started",
                    "event_date": event_from.isoformat(),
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
                    "event_type": "version_ended",
                    "event_date": event_to.isoformat(),
                    "meta": {
                        "version_id": str(version.get("version_id", "")),
                        "version_number": str(version.get("version_number", "")),
                    },
                }
            )

    for relation in relationships:
        source_slug = str(relation.get("source_doc_slug", ""))
        target_slug = str(relation.get("target_doc_slug", ""))
        if source_slug != doc_slug and target_slug != doc_slug:
            continue
        edge_type = str(relation.get("edge_type", "")).upper()
        counterpart = target_slug if source_slug == doc_slug else source_slug
        events.append(
            {
                "event_type": edge_type.lower(),
                "event_date": None,
                "meta": {
                    "counterpart_doc_slug": counterpart,
                    "direction": "outgoing" if source_slug == doc_slug else "incoming",
                },
            }
        )

    events.sort(key=lambda row: row.get("event_date") or "9999-12-31")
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
        "events": events,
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
        # Current corpus is mostly single-version. Gracefully fallback to full law text.
        aggregate = "\n".join(str(section.get("raw_text", "")) for section in sections)
        from_text = aggregate
        to_text = aggregate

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
    }

