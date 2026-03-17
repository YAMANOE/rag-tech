from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from langchain_google_genai import GoogleGenerativeAIEmbeddings
from nebula3.Config import Config
from nebula3.gclient.net import ConnectionPool
from pydantic import SecretStr

from app.core.config import settings

logger = logging.getLogger(__name__)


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
    config = Config()
    config.max_connection_pool_size = 5

    pool = ConnectionPool()
    ok = pool.init([(settings.nebula_host, settings.nebula_port)], config)
    if not ok:
        raise RuntimeError("Unable to initialize NebulaGraph connection pool.")
    return pool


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
    Collects JSON files for ingestion.
    Prioritizes 'docs/' (full documents) over 'summaries/'.
    """
    docs_dir = base_path / "docs"
    summaries_dir = base_path / "summaries"
    
    files_full: list[Path] = []
    files_summary: list[Path] = []

    # 1. Look for full documents
    if docs_dir.exists():
        files_full = sorted(docs_dir.glob("*.json"))
    
    # 2. Look for summaries
    if summaries_dir.exists():
        files_summary = sorted(summaries_dir.glob("*_summary.json"))

    # 3. Direct directory check (if base_path itself contains JSONs)
    if not files_full and not files_summary:
        for path in sorted(base_path.glob("*.json")):
            if path.name == "documents_index.json":
                continue
            if path.name.endswith("_summary.json"):
                files_summary.append(path)
            else:
                files_full.append(path)

    # Logging warnings if inconsistent
    if not files_full and files_summary:
        logger.warning(
            "No full documents found in '%s'. Ingesting ONLY summaries. "
            "Relationships and full text search will be LIMITED.", 
            docs_dir
        )
    elif files_full:
        logger.info("Found %d full documents for ingestion in '%s'.", len(files_full), docs_dir)

    # Merge: Full documents first, then any summaries not covered by full documents
    # (Using slug mapping to avoid duplicates)
    slug_map: dict[str, Path] = {}
    
    # Add summaries first as a base
    for p in files_summary:
        slug = p.name.replace("_summary.json", "")
        slug_map[slug] = p
        
    # Overwrite/Add with full documents (priority)
    for p in files_full:
        slug = p.stem
        slug_map[slug] = p

    return list(slug_map.values())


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
    return (
        f"INSERT VERTEX IF NOT EXISTS {tag}({props}) "
        f'VALUES "{_escape(vid)}":({values});'
    )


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
    assignments = ", ".join(f"{name}=\"{_escape(value)}\"" for name, value in fields)
    return f"UPDATE VERTEX ON {tag} \"{_escape(vid)}\" SET {assignments};"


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


class StructuredGraphIngestor:
    def __init__(
        self,
        embedding_batch_size: int | None = None,
        embedding_min_interval_seconds: float | None = None,
    ) -> None:
        if not settings.google_api_key.strip():
            raise RuntimeError("GOOGLE_API_KEY is required to generate section embeddings.")

        self._embedding_models = settings.embedding_models
        self._unsupported_embedding_models: set[str] = set()
        resolved_batch_size = (
            embedding_batch_size if embedding_batch_size is not None else settings.ingestion_embedding_batch_size
        )
        resolved_min_interval = (
            embedding_min_interval_seconds
            if embedding_min_interval_seconds is not None
            else settings.ingestion_embedding_min_interval_seconds
        )
        self._embedding_batch_size = max(1, resolved_batch_size)
        self._embedding_min_interval_seconds = max(0.0, resolved_min_interval)
        self._last_embedding_call_at = 0.0
        self._embedding_disabled_for_run = False
        self._embedding_disabled_reason = ""
        self._logged_embedding_unavailable = False

    def _validate_embeddings_or_raise(self, texts: list[str], vectors: list[list[float]], context: str) -> None:
        if len(vectors) != len(texts):
            raise RuntimeError(
                f"Embedding generation mismatch for {context}: expected {len(texts)} vectors, got {len(vectors)}"
            )

        if not settings.ingestion_require_embeddings:
            return

        for idx, vector in enumerate(vectors):
            if not isinstance(vector, list) or len(vector) != settings.nebula_section_embedding_dim:
                raise RuntimeError(
                    f"Missing/invalid embedding for {context} item {idx + 1}; "
                    f"expected dimension {settings.nebula_section_embedding_dim}, got {len(vector) if isinstance(vector, list) else 'non-list'}"
                )

    def _verify_embedding_integrity(self, session, doc_slug: str | None = None) -> None:
        where_clause = ""
        if doc_slug:
            where_clause = f'WHERE s.Section.doc_slug == "{_escape(doc_slug)}"'

        query = f"""
        USE {settings.nebula_space};
        MATCH (s:Section)
        {where_clause}
        RETURN s.Section.section_id AS section_id,
               s.Section.doc_slug AS doc_slug,
               s.Section.embedding AS embedding
        LIMIT 1000000;
        """

        raw = session.execute_json(query)
        parsed = json.loads(raw)
        rows = _extract_rows(parsed)

        invalid_rows: list[tuple[str, str]] = []
        for row in rows:
            section_id = _str(row.get("section_id"))
            row_doc_slug = _str(row.get("doc_slug"))
            embedding_raw = row.get("embedding")

            if not isinstance(embedding_raw, str) or not embedding_raw.strip():
                invalid_rows.append((section_id, row_doc_slug))
                continue

            try:
                values = json.loads(embedding_raw)
                if not isinstance(values, list) or len(values) != settings.nebula_section_embedding_dim:
                    invalid_rows.append((section_id, row_doc_slug))
            except Exception:
                invalid_rows.append((section_id, row_doc_slug))

        if invalid_rows:
            sample = ", ".join(
                f"{section_id or 'unknown'}@{slug or 'unknown'}" for section_id, slug in invalid_rows[:5]
            )
            scope = f"doc_slug '{doc_slug}'" if doc_slug else "all documents"
            raise RuntimeError(
                f"Embedding integrity check failed for {scope}: {len(invalid_rows)} invalid section embeddings. Sample: {sample}"
            )

    def _wait_for_embedding_rate_limit(self) -> None:
        if self._embedding_min_interval_seconds <= 0:
            return
        now = time.monotonic()
        elapsed = now - self._last_embedding_call_at
        remaining = self._embedding_min_interval_seconds - elapsed
        if remaining > 0:
            time.sleep(remaining)

    def _embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        if self._embedding_disabled_for_run:
            if not self._logged_embedding_unavailable:
                logger.warning(
                    "Embedding disabled for this run after provider failure: %s",
                    self._embedding_disabled_reason or "unknown",
                )
                self._logged_embedding_unavailable = True
            return [[] for _ in texts]

        candidate_models = [name for name in self._embedding_models if name not in self._unsupported_embedding_models]
        if not candidate_models:
            logger.warning("No supported embedding models available; sections will be ingested without vectors.")
            return [[] for _ in texts]

        last_error: Exception | None = None
        for model_name in candidate_models:
            try:
                client = GoogleGenerativeAIEmbeddings(
                    model=model_name,
                    google_api_key=SecretStr(settings.google_api_key),
                    output_dimensionality=768,
                )

                vectors: list[list[float]] = []
                for i in range(0, len(texts), self._embedding_batch_size):
                    chunk = texts[i : i + self._embedding_batch_size]
                    attempts = 0
                    while True:
                        try:
                            self._wait_for_embedding_rate_limit()
                            chunk_vectors = client.embed_documents(chunk)
                            self._last_embedding_call_at = time.monotonic()
                            break
                        except Exception as exc:
                            attempts += 1
                            if _is_backoff_worthy_error(exc) and settings.ingestion_require_embeddings:
                                if attempts > settings.ingestion_embedding_retry_attempts:
                                    raise
                                delay = settings.ingestion_embedding_retry_delay_seconds
                                logger.warning(
                                    "Embedding quota/rate limit hit (model=%s, chunk=%d, attempt=%d). Retrying in %ds...",
                                    model_name,
                                    (i // self._embedding_batch_size) + 1,
                                    attempts,
                                    delay,
                                )
                                time.sleep(delay)
                                continue
                            raise
                    vectors.extend(chunk_vectors)

                if len(vectors) == len(texts):
                    return vectors

                logger.warning(
                    "Embedding response size mismatch for model %s; expected=%d got=%d",
                    model_name,
                    len(texts),
                    len(vectors),
                )
            except Exception as exc:
                last_error = exc
                if _is_not_found_error(exc):
                    self._unsupported_embedding_models.add(model_name)
                    logger.warning("Embedding model %s is unavailable and will be skipped for this run.", model_name)
                    continue
                if _is_backoff_worthy_error(exc):
                    if settings.ingestion_require_embeddings:
                        logger.warning(
                            "Embedding provider is quota/rate-limited in strict mode; moving to next model candidate."
                        )
                        continue
                    self._embedding_disabled_for_run = True
                    self._embedding_disabled_reason = str(exc)
                    logger.warning(
                        "Embedding provider rate-limited/quota-limited; disabling embeddings for the rest of this run."
                    )
                    break
                continue

        logger.warning("Embedding generation unavailable; sections will be ingested without vectors. Last error: %s", last_error)
        return [[] for _ in texts]

    def ingest_directory(self, structured_dir: str, max_documents: int | None = None) -> dict[str, Any]:
        base_path = Path(structured_dir).resolve()
        if not base_path.exists():
            raise RuntimeError(f"Structured directory does not exist: {base_path}")

        files = _collect_structured_files(base_path)
        if not files:
            logger.info("No JSON files found for ingestion in %s", base_path)
            return {"files": 0, "documents": 0, "sections": 0, "relationships": 0, "status": "no_files"}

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
        processed_documents = 0

        try:
            _run_command(session, f"USE {settings.nebula_space};")

            for file_path in files:
                if max_documents is not None and processed_documents >= max_documents:
                    break

                try:
                    payload = json.loads(file_path.read_text(encoding="utf-8"))
                except Exception as exc:
                    logger.error("Failed to parse JSON file %s: %s", file_path, exc)
                    continue

                ingested = False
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
                counters["files"] += 1
                
                if counters["files"] % 10 == 0:
                    logger.info("Ingestion progress: %d files processed...", counters["files"])

            self._verify_embedding_integrity(session)

        finally:
            try:
                session.release()
            except Exception:
                pass
            try:
                pool.close()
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
            try:
                pool.close()
            except Exception:
                pass

        logger.info("Single-document ingestion completed for %s: %s", doc_slug, counters)
        return counters

    def _ingest_summary_payload(
        self,
        session,
        summary: dict[str, Any],
        counters: dict[str, int],
    ) -> bool:
        doc_slug = _str(summary.get("doc_slug"))
        doc_id = _str(summary.get("doc_id"))
        if not doc_slug or not doc_id:
            return False

        title_ar = _str(summary.get("title_ar"))
        title_en = _str(summary.get("title_en"))

        _insert_vertex_dynamic(
            session,
            "Document",
            doc_id,
            [
                ("doc_id", doc_id),
                ("doc_slug", doc_slug),
                ("title_ar", title_ar),
                ("title_en", title_en),
            ],
        )

        version_vid = f"{doc_slug}-v1"
        _insert_vertex_dynamic(
            session,
            "Version",
            version_vid,
            [
                ("version_id", version_vid),
                ("version_label", "v1"),
                ("issue_date", _str(summary.get("effective_date") or summary.get("publication_date"))),
            ],
        )
        _insert_edge_dynamic(session, "HAS_VERSION", doc_id, version_vid, _timestamp())

        summary_section_vid = f"{version_vid}-sum-0001"
        summary_text = "\n".join(
            [
                f"العنوان: {_str(summary.get('title_ar'))}",
                f"النوع: {_str(summary.get('doc_type'))}",
                f"الحالة: {_str(summary.get('status_normalized') or summary.get('status'))}",
                f"الأساس القانوني: {_str(summary.get('legal_basis_text'))}",
                f"الموضوع الرئيسي: {_str(summary.get('primary_topic_ar') or summary.get('primary_topic'))}",
            ]
        )
        
        # Generate embedding for the summary text
        vectors = self._embed_documents([summary_text])
        self._validate_embeddings_or_raise([summary_text], vectors, f"summary:{doc_slug}")
        embedding_str = _embedding_text(vectors[0]) if vectors else "[]"

        _insert_vertex_dynamic(
            session,
            "Section",
            summary_section_vid,
            [
                ("section_id", summary_section_vid),
                ("doc_slug", doc_slug),
                ("section_label", "summary"),
                ("normalized_text", summary_text),
                ("raw_text", summary_text),
                ("embedding", embedding_str),
            ],
        )
        _update_vertex_dynamic(
            session,
            "Section",
            summary_section_vid,
            [
                ("doc_slug", doc_slug),
                ("section_label", "summary"),
                ("normalized_text", summary_text),
                ("raw_text", summary_text),
                ("embedding", embedding_str),
            ],
        )
        _insert_edge_dynamic(session, "HAS_SECTION", version_vid, summary_section_vid, _timestamp())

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
                ],
            )
            _insert_edge_dynamic(session, "BASED_ON", doc_id, target_doc_id, _timestamp())
            counters["relationships"] += 1

        counters["documents"] += 1
        counters["sections"] += 1
        return True

    def _ingest_document_payload(
        self,
        session,
        payload: dict[str, Any],
        counters: dict[str, int],
    ) -> bool:
        doc = payload.get("document", {})
        if not isinstance(doc, dict):
            return False

        doc_id = _str(doc.get("doc_id"))
        doc_slug = _str(doc.get("doc_slug"))
        if not doc_id or not doc_slug:
            return False

        title_ar = _str(doc.get("title_ar"))
        title_en = _str(doc.get("title_en"))

        _run_command(
            session,
            f"USE {settings.nebula_space};",
        )
        _insert_vertex_dynamic(
            session,
            "Document",
            doc_id,
            [
                ("doc_id", doc_id),
                ("doc_slug", doc_slug),
                ("title_ar", title_ar),
                ("title_en", title_en),
            ],
        )
        counters["documents"] += 1

        versions = payload.get("versions", [])
        if isinstance(versions, list):
            for version in versions:
                if not isinstance(version, dict):
                    continue
                self._ingest_version(session, doc_id, version)

        sections = payload.get("sections", [])
        if isinstance(sections, list):
            section_texts: list[str] = []
            section_rows: list[dict[str, Any]] = []

            for section in sections:
                if not isinstance(section, dict):
                    continue
                normalized_text = _str(section.get("normalized_text"))
                if not normalized_text.strip():
                    normalized_text = _str(section.get("original_text"))
                section_texts.append(normalized_text)
                section_rows.append(section)

            vectors: list[list[float]] = []
            if section_texts:
                vectors = self._embed_documents(section_texts)
                self._validate_embeddings_or_raise(section_texts, vectors, f"sections:{doc_slug}")

            for idx, section in enumerate(section_rows):
                vector = vectors[idx] if idx < len(vectors) else []
                self._ingest_section(session, section, vector)
                counters["sections"] += 1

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
                    counters["relationships"] += 1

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
            ],
        )

        _insert_edge_dynamic(session, "HAS_VERSION", doc_id, version_id, _timestamp())

    def _ingest_section(self, session, section: dict[str, Any], embedding: list[float]) -> None:
        section_id = _str(section.get("section_id"))
        version_id = _str(section.get("version_id"))
        if not section_id or not version_id:
            return

        doc_slug = _str(section.get("doc_slug"))
        section_label = _str(section.get("section_label"))
        normalized_text = _str(section.get("normalized_text"))
        raw_text = _str(section.get("original_text"))
        embedding_str = _embedding_text(embedding) if embedding else "[]"

        _insert_vertex_dynamic(
            session,
            "Section",
            section_id,
            [
                ("section_id", section_id),
                ("doc_slug", doc_slug),
                ("section_label", section_label),
                ("normalized_text", normalized_text),
                ("raw_text", raw_text),
                ("embedding", embedding_str),
            ],
        )
        _update_vertex_dynamic(
            session,
            "Section",
            section_id,
            [
                ("doc_slug", doc_slug),
                ("section_label", section_label),
                ("normalized_text", normalized_text),
                ("raw_text", raw_text),
                ("embedding", embedding_str),
            ],
        )

        _insert_edge_dynamic(session, "HAS_SECTION", version_id, section_id, _timestamp())

    def _ingest_entity(self, session, entity: dict[str, Any]) -> None:
        entity_id = _str(entity.get("entity_id"))
        if not entity_id:
            return

        name_ar = _str(entity.get("entity_name_ar"))
        entity_type = _str(entity.get("entity_type"))

        _insert_vertex_dynamic(
            session,
            "Entity",
            entity_id,
            [
                ("entity_id", entity_id),
                ("name_ar", name_ar),
                ("entity_type", entity_type),
            ],
        )

    def _ingest_topic(self, session, doc_id: str, topic: dict[str, Any]) -> None:
        topic_id = _str(topic.get("topic_id"))
        if not topic_id:
            return

        name_ar = _str(topic.get("topic_name_ar"))
        name_en = _str(topic.get("topic_name_en"))

        _insert_vertex_dynamic(
            session,
            "Topic",
            topic_id,
            [
                ("topic_id", topic_id),
                ("name_ar", name_ar),
                ("name_en", name_en),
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
        target_doc_slug = _str(relation.get("target_doc_slug"))

        if not edge_type or not source_doc_id or not target_doc_id:
            return False

        supported = {
            "AMENDS",
            "REPEALS",
            "BASED_ON",
            "IMPLEMENTS",
            "SUPPLEMENTS",
            "SUPERSEDES",
            "REFERS_TO",
        }
        if edge_type not in supported:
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
            ],
        )

        _insert_edge_dynamic(session, edge_type, source_doc_id, target_doc_id, _timestamp())
        return True
