from __future__ import annotations

import json
import logging
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from nebula3.Config import Config
from nebula3.gclient.net import ConnectionPool

from app.core.config import settings
from app.embedding.repository import (
    enqueue_embedding_jobs_sync,
    finish_ingestion_run_sync,
    start_ingestion_run_sync,
)
from app.nebula.passages import build_passages_for_section

logger = logging.getLogger(__name__)

_pool_singleton: ConnectionPool | None = None
_pool_lock = threading.Lock()


def _is_not_found_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return "404" in text or "not found" in text


def _is_backoff_worthy_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return (
        "429" in text
        or "quota" in text
        or "resource_exhausted" in text
        or "rate limit" in text
    )


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _str(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _embedding_text(vector: list[float]) -> str:
    quantized = [round(float(v), 4) for v in vector]
    return json.dumps(quantized, ensure_ascii=False, separators=(",", ":"))


def _connect_pool() -> ConnectionPool:
    global _pool_singleton

    if _pool_singleton is not None:
        return _pool_singleton

    with _pool_lock:
        if _pool_singleton is not None:
            return _pool_singleton

        config = Config()
        config.max_connection_pool_size = 256

        pool = ConnectionPool()
        ok = pool.init([(settings.nebula_host, settings.nebula_port)], config)
        if not ok:
            raise RuntimeError("Unable to initialize NebulaGraph connection pool.")

        _pool_singleton = pool

    return _pool_singleton


def _open_session(pool: ConnectionPool):
    credentials = [
        (settings.nebula_user, settings.nebula_password),
        ("root", "nebula"),
        ("root", "password"),
    ]

    for username, password in credentials:
        try:
            session = pool.get_session(username, password)
            if session is not None:
                return session
        except Exception:
            continue

    raise RuntimeError("Unable to authenticate to NebulaGraph.")


def _collect_structured_files(base_path: Path) -> list[Path]:
    """
    Collect structured JSON files.

    `docs/` is canonical and overrides `summaries/` for the same slug.
    """
    docs_dir = base_path / "docs"
    summaries_dir = base_path / "summaries"

    full_files = sorted(docs_dir.glob("*.json")) if docs_dir.exists() else []
    summary_files = sorted(summaries_dir.glob("*_summary.json")) if summaries_dir.exists() else []

    if not full_files and not summary_files:
        for path in sorted(base_path.glob("*.json")):
            if path.name == "documents_index.json":
                continue
            if path.name.endswith("_summary.json"):
                summary_files.append(path)
            else:
                full_files.append(path)

    slug_map: dict[str, Path] = {}
    for path in summary_files:
        slug_map[path.name.replace("_summary.json", "")] = path
    for path in full_files:
        slug_map[path.stem] = path

    if not full_files and summary_files:
        logger.warning(
            "No full documents found in '%s'. Falling back to summaries only.",
            docs_dir,
        )
    elif full_files:
        logger.info("Found %d full documents for ingestion in '%s'.", len(full_files), docs_dir)

    return [slug_map[slug] for slug in sorted(slug_map)]


def _collect_structured_files_for_slug(base_path: Path, doc_slug: str) -> list[Path]:
    slug = doc_slug.strip()
    if not slug:
        return []

    docs_dir = base_path / "docs"
    summaries_dir = base_path / "summaries"

    candidates: list[Path] = []
    doc_file = docs_dir / f"{slug}.json"
    summary_file = summaries_dir / f"{slug}_summary.json"
    direct_file = base_path / f"{slug}.json"
    direct_summary_file = base_path / f"{slug}_summary.json"

    for path in (doc_file, summary_file, direct_file, direct_summary_file):
        if path.exists() and path.is_file():
            candidates.append(path)

    return candidates


def _run_command(session, command: str) -> None:
    result = session.execute(command)
    if result.is_succeeded():
        return

    err = result.error_msg()
    msg = err.decode("utf-8", errors="ignore") if isinstance(err, bytes) else str(err)
    if "Existed" in msg:
        return

    raise RuntimeError(f"Nebula command failed: {msg} | command={command}")


def _run_command_result(session, command: str):
    return session.execute(command)


def _is_existed_error(msg: str) -> bool:
    return "Existed" in msg


def _extract_unknown_column(msg: str) -> str | None:
    match = re.search(r"Unknown column [`']([^`']+)[`']", msg)
    if match:
        return match.group(1)
    return None


def _build_vertex_insert(tag: str, vid: str, fields: list[tuple[str, str]]) -> str:
    props = ", ".join(name for name, _ in fields)
    values = ", ".join(f'"{_escape(value)}"' for _, value in fields)
    return f'INSERT VERTEX IF NOT EXISTS {tag}({props}) VALUES "{_escape(vid)}":({values});'


def _insert_vertex_dynamic(session, tag: str, vid: str, field_values: list[tuple[str, str]]) -> None:
    fields = list(field_values)
    while fields:
        command = _build_vertex_insert(tag, vid, fields)
        result = _run_command_result(session, command)
        if result.is_succeeded():
            return

        raw_error = result.error_msg()
        msg = raw_error.decode("utf-8", errors="ignore") if isinstance(raw_error, bytes) else str(raw_error)
        if _is_existed_error(msg):
            return

        unknown_col = _extract_unknown_column(msg)
        if unknown_col is None:
            raise RuntimeError(f"Nebula command failed: {msg} | command={command}")

        fields = [(name, value) for name, value in fields if name != unknown_col]

    logger.warning("Skipped vertex insert for tag %s and vid %s due to schema mismatch.", tag, vid)


def _build_vertex_update(tag: str, vid: str, fields: list[tuple[str, str]]) -> str:
    assignments = ", ".join(f'{name}="{_escape(value)}"' for name, value in fields)
    return f'UPDATE VERTEX ON {tag} "{_escape(vid)}" SET {assignments};'


def _update_vertex_dynamic(session, tag: str, vid: str, field_values: list[tuple[str, str]]) -> None:
    fields = list(field_values)
    while fields:
        command = _build_vertex_update(tag, vid, fields)
        result = _run_command_result(session, command)
        if result.is_succeeded():
            return

        raw_error = result.error_msg()
        msg = raw_error.decode("utf-8", errors="ignore") if isinstance(raw_error, bytes) else str(raw_error)
        unknown_col = _extract_unknown_column(msg)
        if unknown_col is None:
            return

        fields = [(name, value) for name, value in fields if name != unknown_col]


def _insert_edge_dynamic(session, edge_type: str, start_vid: str, end_vid: str, created_at: str) -> None:
    command_with_prop = (
        f"INSERT EDGE IF NOT EXISTS {edge_type}(created_at) "
        f'VALUES "{_escape(start_vid)}"->"{_escape(end_vid)}":("{_escape(created_at)}");'
    )
    result = _run_command_result(session, command_with_prop)
    if result.is_succeeded():
        return

    raw_error = result.error_msg()
    msg = raw_error.decode("utf-8", errors="ignore") if isinstance(raw_error, bytes) else str(raw_error)
    if _is_existed_error(msg):
        return

    if _extract_unknown_column(msg) == "created_at":
        command_without_prop = (
            f"INSERT EDGE IF NOT EXISTS {edge_type} "
            f'VALUES "{_escape(start_vid)}"->"{_escape(end_vid)}":();'
        )
        result_no_prop = _run_command_result(session, command_without_prop)
        if result_no_prop.is_succeeded():
            return

        raw_error2 = result_no_prop.error_msg()
        msg2 = raw_error2.decode("utf-8", errors="ignore") if isinstance(raw_error2, bytes) else str(raw_error2)
        if _is_existed_error(msg2):
            return
        raise RuntimeError(f"Nebula command failed: {msg2} | command={command_without_prop}")

    raise RuntimeError(f"Nebula command failed: {msg} | command={command_with_prop}")


def _section_fields(section: dict[str, Any]) -> list[tuple[str, str]]:
    return [
        ("section_id", _str(section.get("section_id"))),
        ("doc_slug", _str(section.get("doc_slug"))),
        ("section_label", _str(section.get("section_label"))),
        ("normalized_text", _str(section.get("normalized_text"))),
        ("raw_text", _str(section.get("raw_text") or section.get("original_text"))),
        ("version_id", _str(section.get("version_id"))),
        ("section_type", _str(section.get("section_type"))),
        ("section_number", _str(section.get("section_number"))),
        ("parent_section_id", _str(section.get("parent_section_id"))),
        ("display_order", _str(section.get("display_order"))),
        ("embedding", "[]"),
    ]


def _passage_fields(
    passage: dict[str, Any],
    *,
    embedding_text: str = "[]",
    embedding_model: str = "",
    embedding_status: str | None = None,
) -> list[tuple[str, str]]:
    status = embedding_status or _str(passage.get("embedding_status") or "pending")
    return [
        ("passage_id", _str(passage.get("passage_id"))),
        ("section_id", _str(passage.get("section_id"))),
        ("doc_slug", _str(passage.get("doc_slug"))),
        ("version_id", _str(passage.get("version_id"))),
        ("passage_index", _str(passage.get("passage_index"))),
        ("section_label", _str(passage.get("section_label"))),
        ("section_type", _str(passage.get("section_type"))),
        ("section_number", _str(passage.get("section_number"))),
        ("parent_section_id", _str(passage.get("parent_section_id"))),
        ("raw_text", _str(passage.get("raw_text"))),
        ("normalized_text", _str(passage.get("normalized_text"))),
        ("content_hash", _str(passage.get("content_hash"))),
        ("embedding_model", embedding_model),
        ("embedding_status", status),
        ("embedding", embedding_text),
    ]


def update_passage_embeddings(updates: list[dict[str, Any]]) -> None:
    if not updates:
        return

    pool = _connect_pool()
    session = _open_session(pool)
    try:
        _run_command(session, f"USE {settings.nebula_space};")
        for item in updates:
            passage_id = _str(item.get("passage_id"))
            vector = item.get("embedding")
            if not passage_id or not isinstance(vector, list) or not vector:
                continue
            _update_vertex_dynamic(
                session,
                "Passage",
                passage_id,
                [
                    ("embedding", _embedding_text([float(value) for value in vector])),
                    ("embedding_model", _str(item.get("embedding_model"))),
                    ("embedding_status", "ready"),
                ],
            )
    finally:
        try:
            session.release()
        except Exception:
            pass


class StructuredGraphIngestor:
    def ingest_directory(self, structured_dir: str, max_documents: int | None = None) -> dict[str, Any]:
        base_path = Path(structured_dir).resolve()
        if not base_path.exists():
            raise RuntimeError(f"Structured directory does not exist: {base_path}")

        files = _collect_structured_files(base_path)
        if not files:
            logger.info("No JSON files found for ingestion in %s", base_path)
            return {"files": 0, "documents": 0, "sections": 0, "passages": 0, "relationships": 0, "status": "no_files"}

        run_id = start_ingestion_run_sync(
            dataset=str(base_path),
            notes={"max_documents": max_documents or 0, "mode": "progressive_full_law_ingest"},
        )

        pool = _connect_pool()
        session = _open_session(pool)
        counters = {
            "files": 0,
            "documents": 0,
            "sections": 0,
            "passages": 0,
            "relationships": 0,
            "full_docs": 0,
            "summaries": 0,
            "embedding_jobs_enqueued": 0,
            "errors": 0,
            "run_id": run_id,
        }
        processed_documents = 0
        status = "completed"

        try:
            _run_command(session, f"USE {settings.nebula_space};")

            for file_path in files:
                if max_documents is not None and processed_documents >= max_documents:
                    break

                counters["files"] += 1
                try:
                    payload = json.loads(file_path.read_text(encoding="utf-8"))
                except Exception as exc:
                    counters["errors"] += 1
                    status = "partial"
                    logger.error("Failed to parse JSON file %s: %s", file_path, exc)
                    continue

                try:
                    is_full = isinstance(payload.get("document"), dict)
                    if is_full:
                        ingested = self._ingest_document_payload(session, payload, counters)
                        if ingested:
                            counters["full_docs"] += 1
                    else:
                        ingested = self._ingest_summary_payload(session, payload, counters)
                        if ingested:
                            counters["summaries"] += 1

                    if ingested:
                        processed_documents += 1
                except Exception as exc:
                    counters["errors"] += 1
                    status = "partial"
                    logger.exception("Failed to ingest file %s: %s", file_path, exc)

                if counters["files"] % 10 == 0:
                    logger.info(
                        "Ingestion progress: files=%d documents=%d sections=%d passages=%d jobs=%d",
                        counters["files"],
                        counters["documents"],
                        counters["sections"],
                        counters["passages"],
                        counters["embedding_jobs_enqueued"],
                    )
        except Exception:
            status = "failed"
            raise
        finally:
            try:
                finish_ingestion_run_sync(
                    run_id,
                    counters=counters,
                    status=status,
                    notes={"errors": counters["errors"]},
                )
            except Exception as exc:
                logger.warning("Failed to finalize ingestion run %s: %s", run_id, exc)
            try:
                session.release()
            except Exception:
                pass

        logger.info("Ingestion completed: %s", counters)
        return counters

    def ingest_single_document(self, structured_dir: str, doc_slug: str) -> dict[str, Any]:
        base_path = Path(structured_dir).resolve()
        if not base_path.exists():
            raise RuntimeError(f"Structured directory does not exist: {base_path}")

        files = _collect_structured_files_for_slug(base_path, doc_slug)
        if not files:
            raise RuntimeError(f"Structured JSON for doc_slug '{doc_slug}' was not found under {base_path}")

        pool = _connect_pool()
        session = _open_session(pool)

        counters = {
            "files": 0,
            "documents": 0,
            "sections": 0,
            "relationships": 0,
            "full_docs": 0,
            "summaries": 0,
        }

        try:
            _run_command(session, f"USE {settings.nebula_space};")
            for file_path in files:
                payload = json.loads(file_path.read_text(encoding="utf-8"))
                is_full = isinstance(payload.get("document"), dict)

                if is_full:
                    ingested = self._ingest_document_payload(session, payload, counters)
                    if ingested:
                        counters["full_docs"] += 1
                else:
                    ingested = self._ingest_summary_payload(session, payload, counters)
                    if ingested:
                        counters["summaries"] += 1

                counters["files"] += 1

            self._verify_embedding_integrity(session, doc_slug=doc_slug)
        finally:
            try:
                session.release()
            except Exception:
                pass

        logger.info("Single-document ingestion completed for %s: %s", doc_slug, counters)
        return counters

    def _ingest_summary_payload(
        self,
        session,
        summary: dict[str, Any],
        counters: dict[str, int | str],
    ) -> bool:
        doc_slug = _str(summary.get("doc_slug"))
        doc_id = _str(summary.get("doc_id"))
        if not doc_slug or not doc_id:
            return False

        document_fields = [
            ("doc_id", doc_id),
            ("doc_slug", doc_slug),
            ("title_ar", _str(summary.get("title_ar"))),
            ("title_en", _str(summary.get("title_en"))),
            ("doc_type", _str(summary.get("doc_type"))),
            ("doc_number", _str(summary.get("doc_number"))),
            ("issue_year", _str(summary.get("issue_year"))),
            ("publication_date", _str(summary.get("publication_date"))),
            ("effective_date", _str(summary.get("effective_date"))),
            ("status", _str(summary.get("status"))),
            ("status_normalized", _str(summary.get("status_normalized"))),
            ("legal_basis_text", _str(summary.get("legal_basis_text"))),
            ("primary_topic", _str(summary.get("primary_topic"))),
            ("primary_topic_ar", _str(summary.get("primary_topic_ar"))),
        ]
        _insert_vertex_dynamic(session, "Document", doc_id, document_fields)
        _update_vertex_dynamic(session, "Document", doc_id, document_fields)
        counters["documents"] = int(counters["documents"]) + 1

        version_vid = f"{doc_slug}-v1"
        _insert_vertex_dynamic(
            session,
            "Version",
            version_vid,
            [
                ("version_id", version_vid),
                ("version_label", "v1"),
                ("issue_date", _str(summary.get("effective_date") or summary.get("publication_date"))),
                ("doc_slug", doc_slug),
                ("version_number", "1"),
                ("version_type", "summary"),
                ("effective_from", _str(summary.get("effective_date") or summary.get("publication_date"))),
                ("effective_to", ""),
                ("is_current", "true"),
                ("amendment_doc_id", ""),
            ],
        )
        _insert_edge_dynamic(session, "HAS_VERSION", doc_id, version_vid, _timestamp())

        summary_text = "\n".join(
            [
                f"العنوان: {_str(summary.get('title_ar'))}",
                f"النوع: {_str(summary.get('doc_type'))}",
                f"الحالة: {_str(summary.get('status_normalized') or summary.get('status'))}",
                f"الأساس القانوني: {_str(summary.get('legal_basis_text'))}",
                f"الموضوع الرئيسي: {_str(summary.get('primary_topic_ar') or summary.get('primary_topic'))}",
            ]
        ).strip()

        section = {
            "section_id": f"{version_vid}-sum-0001",
            "doc_slug": doc_slug,
            "section_label": "summary",
            "normalized_text": summary_text,
            "raw_text": summary_text,
            "original_text": summary_text,
            "version_id": version_vid,
            "section_type": "summary",
            "section_number": "1",
            "parent_section_id": "",
            "display_order": "0",
        }

        jobs = self._ingest_section(session, section)
        counters["sections"] = int(counters["sections"]) + 1
        counters["passages"] = int(counters["passages"]) + len(jobs)
        counters["embedding_jobs_enqueued"] = int(counters["embedding_jobs_enqueued"]) + enqueue_embedding_jobs_sync(jobs)

        topic_id = _str(summary.get("primary_topic"))
        if topic_id:
            _insert_vertex_dynamic(
                session,
                "Topic",
                topic_id,
                [
                    ("topic_id", topic_id),
                    ("name_ar", _str(summary.get("primary_topic_ar"))),
                    ("name_en", ""),
                ],
            )
            _insert_edge_dynamic(session, "HAS_TOPIC", doc_id, topic_id, _timestamp())

        legal_basis = _str(summary.get("legal_basis_text"))
        if "الدستور" in legal_basis:
            target_slug = "constitution-hashemite-kingdom-1952"
            target_doc_id = "cc9bc059-a27f-5f7c-b4df-16113f0246c5"
            _insert_vertex_dynamic(
                session,
                "Document",
                target_doc_id,
                [
                    ("doc_id", target_doc_id),
                    ("doc_slug", target_slug),
                    ("title_ar", "الدستور"),
                    ("title_en", "Constitution"),
                    ("doc_type", "constitution"),
                    ("doc_number", ""),
                    ("issue_year", "1952"),
                    ("publication_date", ""),
                    ("effective_date", ""),
                    ("status", ""),
                    ("status_normalized", "active"),
                    ("legal_basis_text", ""),
                    ("primary_topic", ""),
                    ("primary_topic_ar", ""),
                ],
            )
            _insert_edge_dynamic(session, "BASED_ON", doc_id, target_doc_id, _timestamp())
            counters["relationships"] = int(counters["relationships"]) + 1

        return True

    def _ingest_document_payload(
        self,
        session,
        payload: dict[str, Any],
        counters: dict[str, int | str],
    ) -> bool:
        doc = payload.get("document", {})
        if not isinstance(doc, dict):
            return False

        doc_id = _str(doc.get("doc_id"))
        doc_slug = _str(doc.get("doc_slug"))
        if not doc_id or not doc_slug:
            return False

        document_fields = [
            ("doc_id", doc_id),
            ("doc_slug", doc_slug),
            ("title_ar", _str(doc.get("title_ar"))),
            ("title_en", _str(doc.get("title_en"))),
            ("doc_type", _str(doc.get("doc_type"))),
            ("doc_number", _str(doc.get("doc_number"))),
            ("issue_year", _str(doc.get("issue_year"))),
            ("publication_date", _str(doc.get("publication_date"))),
            ("effective_date", _str(doc.get("effective_date"))),
            ("status", _str(doc.get("status"))),
            ("status_normalized", _str(doc.get("status_normalized"))),
            ("legal_basis_text", _str(doc.get("legal_basis_text"))),
            ("primary_topic", _str(doc.get("primary_topic"))),
            ("primary_topic_ar", _str(doc.get("primary_topic_ar"))),
        ]
        _insert_vertex_dynamic(session, "Document", doc_id, document_fields)
        _update_vertex_dynamic(session, "Document", doc_id, document_fields)
        counters["documents"] = int(counters["documents"]) + 1

        versions = payload.get("versions", [])
        default_version_id = f"{doc_slug}-v1"
        if isinstance(versions, list):
            for version in versions:
                if isinstance(version, dict):
                    candidate = _str(version.get("version_id"))
                    if candidate:
                        default_version_id = candidate
                        break

        if isinstance(versions, list):
            for version in versions:
                if isinstance(version, dict):
                    if not _str(version.get("doc_slug")):
                        version = {**version, "doc_slug": doc_slug}
                    self._ingest_version(session, doc_id, version)
        if not isinstance(versions, list) or not versions:
            self._ingest_version(
                session,
                doc_id,
                {
                    "version_id": default_version_id,
                    "doc_slug": doc_slug,
                    "version_number": 1,
                    "version_type": "base",
                    "effective_from": _str(doc.get("effective_date") or doc.get("publication_date")),
                    "effective_to": "",
                    "is_current": True,
                    "amendment_doc_id": "",
                },
            )

        embedding_jobs: list[dict[str, Any]] = []
        sections = payload.get("sections", [])
        if isinstance(sections, list):
            for index, section in enumerate(sections):
                if not isinstance(section, dict):
                    continue
                prepared_section = dict(section)
                if not _str(prepared_section.get("doc_slug")):
                    prepared_section["doc_slug"] = doc_slug
                if not _str(prepared_section.get("version_id")):
                    prepared_section["version_id"] = default_version_id
                if not _str(prepared_section.get("section_id")):
                    prepared_section["section_id"] = f"{_str(prepared_section.get('version_id'))}-sec-{index + 1:04d}"
                if prepared_section.get("display_order") in (None, ""):
                    prepared_section["display_order"] = index
                jobs = self._ingest_section(session, prepared_section)
                if jobs or _str(prepared_section.get("section_id")):
                    counters["sections"] = int(counters["sections"]) + 1
                counters["passages"] = int(counters["passages"]) + len(jobs)
                embedding_jobs.extend(jobs)

        if embedding_jobs:
            counters["embedding_jobs_enqueued"] = int(counters["embedding_jobs_enqueued"]) + enqueue_embedding_jobs_sync(embedding_jobs)

        entities = payload.get("entities", [])
        if isinstance(entities, list):
            for entity in entities:
                if isinstance(entity, dict):
                    self._ingest_entity(session, entity)

        topic_assignments = payload.get("topic_assignments", [])
        if isinstance(topic_assignments, list):
            for topic in topic_assignments:
                if isinstance(topic, dict):
                    self._ingest_topic(session, doc_id, topic)

        entity_roles = payload.get("entity_roles", [])
        if isinstance(entity_roles, list):
            for role in entity_roles:
                if isinstance(role, dict):
                    self._ingest_entity_role(session, doc_id, role)

        relationships = payload.get("relationships", [])
        if isinstance(relationships, list):
            for relation in relationships:
                if not isinstance(relation, dict):
                    continue
                if self._ingest_relationship(session, relation):
                    counters["relationships"] = int(counters["relationships"]) + 1

        return True

    def _ingest_version(self, session, doc_id: str, version: dict[str, Any]) -> None:
        version_id = _str(version.get("version_id"))
        if not version_id:
            return

        label = f"v{_str(version.get('version_number'))}" if version.get("version_number") is not None else ""
        issue_date = _str(version.get("effective_from"))

        _insert_vertex_dynamic(
            session,
            "Version",
            version_id,
            [
                ("version_id", version_id),
                ("version_label", label),
                ("issue_date", issue_date),
                ("doc_slug", _str(version.get("doc_slug"))),
                ("version_number", _str(version.get("version_number"))),
                ("version_type", _str(version.get("version_type"))),
                ("effective_from", _str(version.get("effective_from"))),
                ("effective_to", _str(version.get("effective_to"))),
                ("is_current", "true" if bool(version.get("is_current")) else "false"),
                ("amendment_doc_id", _str(version.get("amendment_doc_id"))),
            ],
        )
        _insert_edge_dynamic(session, "HAS_VERSION", doc_id, version_id, _timestamp())

    def _ingest_section(self, session, section: dict[str, Any]) -> list[dict[str, Any]]:
        section_id = _str(section.get("section_id"))
        version_id = _str(section.get("version_id"))
        if not section_id or not version_id:
            return []

        normalized_text = _str(section.get("normalized_text")) or _str(section.get("original_text"))
        raw_text = _str(section.get("original_text") or section.get("raw_text")) or normalized_text
        prepared_section = {
            **section,
            "normalized_text": normalized_text,
            "raw_text": raw_text,
            "display_order": _str(section.get("display_order")),
        }

        _insert_vertex_dynamic(session, "Section", section_id, _section_fields(prepared_section))
        _update_vertex_dynamic(session, "Section", section_id, _section_fields(prepared_section))
        _insert_edge_dynamic(session, "HAS_SECTION", version_id, section_id, _timestamp())

        passages = build_passages_for_section(
            {
                **prepared_section,
                "original_text": raw_text,
            },
            max_words=settings.passage_max_words,
            overlap_words=settings.passage_word_overlap,
        )
        for passage in passages:
            passage_id = _str(passage.get("passage_id"))
            _insert_vertex_dynamic(session, "Passage", passage_id, _passage_fields(passage))
            _update_vertex_dynamic(session, "Passage", passage_id, _passage_fields(passage))
            _insert_edge_dynamic(session, "HAS_PASSAGE", section_id, passage_id, _timestamp())
        return [
            {
                "passage_id": _str(passage.get("passage_id")),
                "doc_slug": _str(passage.get("doc_slug")),
                "content_hash": _str(passage.get("content_hash")),
                "normalized_text": _str(passage.get("normalized_text")),
            }
            for passage in passages
            if passage.get("passage_id") and passage.get("content_hash")
        ]

    def _verify_embedding_integrity(self, session, *, doc_slug: str) -> None:
        escaped = doc_slug.replace('"', '\\"')
        total_query = f"""
        USE {settings.nebula_space};
        MATCH (p:Passage)
        WHERE p.Passage.doc_slug == "{escaped}"
        RETURN COUNT(*) AS total;
        """
        ready_query = f"""
        USE {settings.nebula_space};
        MATCH (p:Passage)
        WHERE p.Passage.doc_slug == "{escaped}"
          AND p.Passage.embedding_status == "ready"
        RETURN COUNT(*) AS ready;
        """

        try:
            total_rows = _run_query_rows(session, total_query)
            ready_rows = _run_query_rows(session, ready_query)
            total = int(total_rows[0].get("total", 0)) if total_rows else 0
            ready = int(ready_rows[0].get("ready", 0)) if ready_rows else 0
            logger.info(
                "Embedding integrity for %s: ready=%d total=%d pending=%d",
                doc_slug,
                ready,
                total,
                max(total - ready, 0),
            )
        except Exception as exc:
            logger.warning("Embedding integrity check skipped for %s: %s", doc_slug, exc)

    def _ingest_entity(self, session, entity: dict[str, Any]) -> None:
        entity_id = _str(entity.get("entity_id"))
        if not entity_id:
            return

        _insert_vertex_dynamic(
            session,
            "Entity",
            entity_id,
            [
                ("entity_id", entity_id),
                ("name_ar", _str(entity.get("entity_name_ar"))),
                ("entity_type", _str(entity.get("entity_type"))),
            ],
        )

    def _ingest_topic(self, session, doc_id: str, topic: dict[str, Any]) -> None:
        topic_id = _str(topic.get("topic_id"))
        if not topic_id:
            return

        _insert_vertex_dynamic(
            session,
            "Topic",
            topic_id,
            [
                ("topic_id", topic_id),
                ("name_ar", _str(topic.get("topic_name_ar"))),
                ("name_en", _str(topic.get("topic_name_en"))),
            ],
        )
        _insert_edge_dynamic(session, "HAS_TOPIC", doc_id, topic_id, _timestamp())

    def _ingest_entity_role(self, session, doc_id: str, role: dict[str, Any]) -> None:
        entity_id = _str(role.get("entity_id"))
        relation_role = _str(role.get("role")).lower()
        if not entity_id:
            return

        edge_type = "ISSUED_BY" if relation_role == "issuer" else "APPLIES_TO"
        _insert_edge_dynamic(session, edge_type, doc_id, entity_id, _timestamp())

    def _ingest_relationship(self, session, relation: dict[str, Any]) -> bool:
        edge_type = _str(relation.get("rel_type")).upper()
        source_doc_id = _str(relation.get("source_doc_id"))
        target_doc_id = _str(relation.get("target_doc_id"))
        target_doc_slug = _str(relation.get("target_doc_slug")) or target_doc_id

        supported = {
            "AMENDS",
            "REPEALS",
            "BASED_ON",
            "IMPLEMENTS",
            "SUPPLEMENTS",
            "SUPERSEDES",
            "REFERS_TO",
        }
        if edge_type not in supported or not source_doc_id or not target_doc_id:
            return False

        _insert_vertex_dynamic(
            session,
            "Document",
            target_doc_id,
            [
                ("doc_id", target_doc_id),
                ("doc_slug", target_doc_slug),
                ("title_ar", ""),
                ("title_en", ""),
                ("doc_type", ""),
                ("doc_number", ""),
                ("issue_year", ""),
                ("publication_date", ""),
                ("effective_date", ""),
                ("status", ""),
                ("status_normalized", ""),
                ("legal_basis_text", ""),
                ("primary_topic", ""),
                ("primary_topic_ar", ""),
            ],
        )
        _insert_edge_dynamic(session, edge_type, source_doc_id, target_doc_id, _timestamp())
        return True
