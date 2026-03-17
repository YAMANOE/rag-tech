from __future__ import annotations

from contextlib import suppress
from datetime import date, datetime
from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from app.conflicts.engine import collect_graph_state


def _parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    text_value = str(value).strip()
    if not text_value:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y"):
        with suppress(ValueError):
            return datetime.strptime(text_value[:10], fmt).date()
    with suppress(ValueError):
        return datetime.fromisoformat(text_value[:10]).date()
    return None


def build_legal_event_snapshot() -> dict[str, list[dict[str, Any]]]:
    state = collect_graph_state()
    documents = state.get("documents", [])
    versions = state.get("versions", [])
    relationships = state.get("relationships", [])

    events: list[dict[str, Any]] = []
    validity: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []

    for doc in documents:
        doc_slug = str(doc.get("doc_slug", "")).strip()
        if not doc_slug:
            continue
        publication_date = _parse_iso_date(str(doc.get("publication_date", "")))
        effective_date = _parse_iso_date(str(doc.get("effective_date", "")))
        if publication_date:
            events.append(
                {
                    "event_type": "published",
                    "doc_slug": doc_slug,
                    "version_id": None,
                    "article_id": None,
                    "event_date": publication_date,
                    "source_ref": "document.publication_date",
                    "payload": {
                        "title_ar": str(doc.get("title_ar", "")),
                        "doc_type": str(doc.get("doc_type", "")),
                    },
                    "confidence": 1.0,
                    "is_inferred": False,
                }
            )
        if effective_date:
            events.append(
                {
                    "event_type": "effective",
                    "doc_slug": doc_slug,
                    "version_id": None,
                    "article_id": None,
                    "event_date": effective_date,
                    "source_ref": "document.effective_date",
                    "payload": {},
                    "confidence": 1.0,
                    "is_inferred": False,
                }
            )

    for version in versions:
        doc_slug = str(version.get("doc_slug", "")).strip()
        version_id = str(version.get("version_id", "")).strip()
        if not doc_slug or not version_id:
            continue
        effective_from = _parse_iso_date(str(version.get("effective_from", "")))
        effective_to = _parse_iso_date(str(version.get("effective_to", "")))
        if effective_from:
            events.append(
                {
                    "event_type": "version_effective_from",
                    "doc_slug": doc_slug,
                    "version_id": version_id,
                    "article_id": None,
                    "event_date": effective_from,
                    "source_ref": "version.effective_from",
                    "payload": {
                        "version_number": str(version.get("version_number", "")),
                        "version_type": str(version.get("version_type", "")),
                    },
                    "confidence": 1.0,
                    "is_inferred": False,
                }
            )
        if effective_to:
            events.append(
                {
                    "event_type": "version_effective_to",
                    "doc_slug": doc_slug,
                    "version_id": version_id,
                    "article_id": None,
                    "event_date": effective_to,
                    "source_ref": "version.effective_to",
                    "payload": {},
                    "confidence": 1.0,
                    "is_inferred": False,
                }
            )

        validity.append(
            {
                "doc_slug": doc_slug,
                "version_id": version_id,
                "article_id": None,
                "valid_from": effective_from,
                "valid_to": effective_to,
                "is_current": str(version.get("is_current", "")).lower() in {"true", "1"},
                "source_ref": "version.validity",
            }
        )

    for relation in relationships:
        source_doc_slug = str(relation.get("source_doc_slug", "")).strip()
        target_doc_slug = str(relation.get("target_doc_slug", "")).strip()
        relation_type = str(relation.get("edge_type", "")).strip().upper()
        if not source_doc_slug or not target_doc_slug or not relation_type:
            continue
        links.append(
            {
                "source_doc_slug": source_doc_slug,
                "source_article_id": None,
                "target_doc_slug": target_doc_slug,
                "target_article_id": None,
                "link_type": relation_type,
                "confidence": 0.95,
                "evidence": {
                    "kind": "graph_edge",
                    "edge_type": relation_type,
                },
            }
        )
        events.append(
            {
                "event_type": relation_type.lower(),
                "doc_slug": source_doc_slug,
                "version_id": None,
                "article_id": None,
                "event_date": None,
                "source_ref": "relationship.edge",
                "payload": {
                    "target_doc_slug": target_doc_slug,
                    "edge_type": relation_type,
                },
                "confidence": 0.95,
                "is_inferred": False,
            }
        )

    return {
        "events": events,
        "validity_intervals": validity,
        "reference_links": links,
    }


async def refresh_legal_event_snapshot(session: AsyncSession, snapshot: dict[str, Any]) -> dict[str, int]:
    events = list(snapshot.get("events", []))
    validity = list(snapshot.get("validity_intervals", []))
    links = list(snapshot.get("reference_links", []))

    await session.execute(text("DELETE FROM analysis.legal_events"))
    await session.execute(text("DELETE FROM analysis.validity_intervals"))
    await session.execute(text("DELETE FROM analysis.reference_links"))

    event_stmt = text(
        """
        INSERT INTO analysis.legal_events (
            event_type,
            doc_slug,
            version_id,
            article_id,
            event_date,
            source_ref,
            payload,
            confidence,
            is_inferred
        ) VALUES (
            :event_type,
            :doc_slug,
            :version_id,
            :article_id,
            :event_date,
            :source_ref,
            :payload,
            :confidence,
            :is_inferred
        )
        """
    ).bindparams(bindparam("payload", type_=JSONB))

    for row in events:
        await session.execute(
            event_stmt,
            {
                "event_type": str(row.get("event_type", "")),
                "doc_slug": str(row.get("doc_slug", "")),
                "version_id": row.get("version_id"),
                "article_id": row.get("article_id"),
                "event_date": row.get("event_date"),
                "source_ref": row.get("source_ref"),
                "payload": row.get("payload", {}),
                "confidence": float(row.get("confidence", 0.0)),
                "is_inferred": bool(row.get("is_inferred", False)),
            },
        )

    validity_stmt = text(
        """
        INSERT INTO analysis.validity_intervals (
            doc_slug,
            version_id,
            article_id,
            valid_from,
            valid_to,
            is_current,
            source_ref
        ) VALUES (
            :doc_slug,
            :version_id,
            :article_id,
            :valid_from,
            :valid_to,
            :is_current,
            :source_ref
        )
        """
    )
    for row in validity:
        await session.execute(
            validity_stmt,
            {
                "doc_slug": row.get("doc_slug"),
                "version_id": row.get("version_id"),
                "article_id": row.get("article_id"),
                "valid_from": row.get("valid_from"),
                "valid_to": row.get("valid_to"),
                "is_current": bool(row.get("is_current", False)),
                "source_ref": row.get("source_ref"),
            },
        )

    links_stmt = text(
        """
        INSERT INTO analysis.reference_links (
            source_doc_slug,
            source_article_id,
            target_doc_slug,
            target_article_id,
            link_type,
            confidence,
            evidence
        ) VALUES (
            :source_doc_slug,
            :source_article_id,
            :target_doc_slug,
            :target_article_id,
            :link_type,
            :confidence,
            :evidence
        )
        """
    ).bindparams(bindparam("evidence", type_=JSONB))
    for row in links:
        await session.execute(
            links_stmt,
            {
                "source_doc_slug": row.get("source_doc_slug"),
                "source_article_id": row.get("source_article_id"),
                "target_doc_slug": row.get("target_doc_slug"),
                "target_article_id": row.get("target_article_id"),
                "link_type": row.get("link_type"),
                "confidence": float(row.get("confidence", 0.0)),
                "evidence": row.get("evidence", {}),
            },
        )

    return {
        "events": len(events),
        "validity_intervals": len(validity),
        "reference_links": len(links),
    }
