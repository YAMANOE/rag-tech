from __future__ import annotations

import logging
import time
from contextlib import suppress

from nebula3.Config import Config
from nebula3.gclient.net import ConnectionPool

from app.core.config import settings

logger = logging.getLogger(__name__)


def _commands() -> list[str]:
    dim = settings.nebula_section_embedding_dim

    return [
        "CREATE SPACE IF NOT EXISTS regtech(partition_num=10, replica_factor=1, vid_type=fixed_string(64));",
        "CREATE TAG IF NOT EXISTS Document(doc_id string, doc_slug string, title_ar string, title_en string);",
        "CREATE TAG IF NOT EXISTS Version(version_id string, version_label string, issue_date string);",
        f"CREATE TAG IF NOT EXISTS Section(section_id string, doc_slug string, section_label string, normalized_text string, raw_text string, embedding FIXED_STRING({max(dim * 8, 2048)}));",
        "ALTER TAG Section ADD (doc_slug string);",
        "ALTER TAG Section ADD (normalized_text string);",
        "CREATE TAG IF NOT EXISTS Entity(entity_id string, name_ar string, entity_type string);",
        "CREATE TAG IF NOT EXISTS Topic(topic_id string, name_ar string, name_en string);",
        "CREATE EDGE IF NOT EXISTS HAS_VERSION(created_at string);",
        "CREATE EDGE IF NOT EXISTS HAS_SECTION(created_at string);",
        "CREATE EDGE IF NOT EXISTS ISSUED_BY(created_at string);",
        "CREATE EDGE IF NOT EXISTS APPLIES_TO(created_at string);",
        "CREATE EDGE IF NOT EXISTS HAS_TOPIC(created_at string);",
        "CREATE EDGE IF NOT EXISTS AMENDS(created_at string);",
        "CREATE EDGE IF NOT EXISTS REPEALS(created_at string);",
        "CREATE EDGE IF NOT EXISTS BASED_ON(created_at string);",
        "CREATE EDGE IF NOT EXISTS IMPLEMENTS(created_at string);",
        "CREATE EDGE IF NOT EXISTS SUPPLEMENTS(created_at string);",
        "CREATE EDGE IF NOT EXISTS SUPERSEDES(created_at string);",
        "CREATE EDGE IF NOT EXISTS REFERS_TO(created_at string);",
        "CREATE TAG INDEX IF NOT EXISTS document_slug_index ON Document(doc_slug(64));",
        "CREATE TAG INDEX IF NOT EXISTS section_slug_index ON Section(doc_slug(64));",
    ]


def _hnsw_index_commands() -> list[str]:
    dim = settings.nebula_section_embedding_dim
    return [
        (
            "CREATE TAG INDEX IF NOT EXISTS section_embedding_index ON Section(embedding) "
            "WITH (index_type = \"HNSW\", dim = "
            f"{dim}, metric = \"cosine\", M = 16, efConstruction = 200);"
        ),
        (
            "CREATE TAG INDEX IF NOT EXISTS section_embedding_index ON Section(embedding) "
            "WITH (index_type = \"HNSW\", dim = "
            f"{dim}, metric = \"COSINE\", M = 16, efConstruction = 200);"
        ),
        "CREATE TAG INDEX IF NOT EXISTS section_embedding_index ON Section(embedding);",
    ]


def _execute_with_retry(
    session,
    command: str,
    retries: int = 8,
    delay_seconds: float = 1.5,
    log_failure: bool = True,
) -> bool:
    for _ in range(retries):
        result = session.execute(command)
        if result.is_succeeded():
            return True

        raw_error = result.error_msg()
        if isinstance(raw_error, bytes):
            error = raw_error.decode("utf-8", errors="ignore")
        else:
            error = str(raw_error)
        if "Host not enough" in error or "SpaceNotFound" in error:
            time.sleep(delay_seconds)
            continue

        if "Existed" in error:
            return True

        if log_failure:
            logger.warning("Nebula schema command failed: %s", command)
            logger.warning("Nebula error: %s", error)
        return False

    if log_failure:
        logger.warning("Nebula schema command failed after retries: %s", command)
    return False


def _get_authenticated_session(pool: ConnectionPool):
    credentials = [
        (settings.nebula_user, settings.nebula_password),
        ("root", "nebula"),
        ("root", "password"),
    ]

    for username, password in credentials:
        try:
            session = pool.get_session(username, password)
            if session is None:
                continue
            logger.info("Nebula authentication succeeded with user '%s'", username)
            return session
        except Exception:
            pass

    raise RuntimeError(
        "Unable to authenticate to NebulaGraph. "
        "Check NEBULA_USER/NEBULA_PASSWORD in .env (common local defaults: root/nebula)."
    )


def init_nebula_schema() -> None:
    config = Config()
    config.max_connection_pool_size = 5

    pool = ConnectionPool()
    ok = False
    last_error: Exception | None = None

    for _ in range(20):
        try:
            ok = pool.init([(settings.nebula_host, settings.nebula_port)], config)
            if ok:
                break
        except Exception as exc:
            last_error = exc
        time.sleep(1.5)

    if not ok:
        if last_error is not None:
            raise RuntimeError(f"Unable to initialize NebulaGraph connection pool: {last_error}")
        raise RuntimeError("Unable to initialize NebulaGraph connection pool")

    try:
        session = _get_authenticated_session(pool)

        try:
            add_hosts_command = (
                f'ADD HOSTS "{settings.nebula_storaged_host}":{settings.nebula_storaged_port};'
            )
            _execute_with_retry(session, add_hosts_command, retries=2, delay_seconds=1.0)
            time.sleep(2)

            base_commands = _commands()
            if base_commands:
                _execute_with_retry(session, base_commands[0], retries=12, delay_seconds=2.0)

            _execute_with_retry(session, "USE regtech;", retries=12, delay_seconds=1.5)

            for command in base_commands[1:]:
                _execute_with_retry(session, command)

            hnsw_ok = False
            for command in _hnsw_index_commands():
                hnsw_ok = _execute_with_retry(
                    session,
                    command,
                    retries=1,
                    delay_seconds=0,
                    log_failure=False,
                )
                if hnsw_ok:
                    break

            if not hnsw_ok:
                logger.warning(
                    "HNSW index creation was skipped/failed. "
                    "Your local Nebula version may not support this syntax yet."
                )
        finally:
            with suppress(Exception):
                session.release()
            time.sleep(0.2)
    finally:
        with suppress(Exception):
            pool.close()
