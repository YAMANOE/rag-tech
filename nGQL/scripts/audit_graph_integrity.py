from __future__ import annotations

import argparse
import json
from contextlib import suppress

from nebula3.Config import Config
from nebula3.gclient.net import ConnectionPool

from app.core.config import settings


CONFLICT_EDGES = "AMENDS|REPEALS|SUPERSEDES"


def _connect() -> ConnectionPool:
    cfg = Config()
    cfg.max_connection_pool_size = 2
    pool = ConnectionPool()
    ok = pool.init([(settings.nebula_host, settings.nebula_port)], cfg)
    if not ok:
        raise RuntimeError("Failed to initialize NebulaGraph connection pool")
    return pool


def _open_session(pool: ConnectionPool):
    for username, password in [
        (settings.nebula_user, settings.nebula_password),
        ("root", "nebula"),
        ("root", "password"),
    ]:
        with suppress(Exception):
            session = pool.get_session(username, password)
            if session is not None:
                return session
    raise RuntimeError("Failed to authenticate with NebulaGraph")


def _extract_rows(payload: dict) -> list[dict]:
    rows: list[dict] = []
    for result in payload.get("results", []) or []:
        columns = result.get("columns", []) or []
        for item in result.get("data", []) or []:
            raw_values = item.get("row", []) or []
            row: dict[str, str] = {}
            for idx, col in enumerate(columns):
                if idx >= len(raw_values):
                    continue
                val = raw_values[idx]
                if isinstance(val, dict):
                    row[col] = val.get("sVal") or val.get("iVal") or val.get("fVal") or val.get("value") or ""
                else:
                    row[col] = str(val)
            rows.append(row)
    return rows


def _run_json(session, query: str) -> list[dict]:
    raw = session.execute_json(query)
    payload = json.loads(raw)
    return _extract_rows(payload)


def _to_int(value: str | int | float | None) -> int:
    try:
        return int(str(value or 0))
    except Exception:
        return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit Nebula legal graph integrity and discoverability")
    parser.add_argument("--doc-slug", default="", help="Optional document slug to scope checks")
    args = parser.parse_args()

    where_doc = ""
    if args.doc_slug.strip():
        escaped = args.doc_slug.strip().replace('"', '\\"')
        where_doc = f'WHERE d.Document.doc_slug == "{escaped}"'

    pool = _connect()
    session = _open_session(pool)

    try:
        checks: dict[str, int] = {}

        checks["documents"] = _to_int(_run_json(session, f"""
        USE {settings.nebula_space};
        MATCH (d:Document)
        {where_doc}
        RETURN count(d) AS c;
        """)[0].get("c"))

        checks["versions"] = _to_int(_run_json(session, f"""
        USE {settings.nebula_space};
        MATCH (d:Document)-[:HAS_VERSION]->(v:Version)
        {where_doc}
        RETURN count(v) AS c;
        """)[0].get("c"))

        checks["sections"] = _to_int(_run_json(session, f"""
        USE {settings.nebula_space};
        MATCH (d:Document)-[:HAS_VERSION]->(:Version)-[:HAS_SECTION]->(s:Section)
        {where_doc}
        RETURN count(s) AS c;
        """)[0].get("c"))

        checks["orphan_versions"] = _to_int(_run_json(session, f"""
        USE {settings.nebula_space};
        MATCH (v:Version)
        WHERE NOT (v)<-[:HAS_VERSION]-(:Document)
        RETURN count(v) AS c;
        """)[0].get("c"))

        checks["orphan_sections"] = _to_int(_run_json(session, f"""
        USE {settings.nebula_space};
        MATCH (s:Section)
        WHERE NOT (s)<-[:HAS_SECTION]-(:Version)
        RETURN count(s) AS c;
        """)[0].get("c"))

        checks["invalid_embeddings"] = _to_int(_run_json(session, f"""
        USE {settings.nebula_space};
        MATCH (s:Section)
        WHERE s.Section.embedding == "[]" OR s.Section.embedding == ""
        RETURN count(s) AS c;
        """)[0].get("c"))

        checks["conflict_edges"] = _to_int(_run_json(session, f"""
        USE {settings.nebula_space};
        MATCH (d:Document)-[e:{CONFLICT_EDGES}]->(t:Document)
        {where_doc}
        RETURN count(e) AS c;
        """)[0].get("c"))

        checks["all_relation_edges"] = _to_int(_run_json(session, f"""
        USE {settings.nebula_space};
        MATCH (d:Document)-[e]->(t:Document)
        {where_doc}
        RETURN count(e) AS c;
        """)[0].get("c"))

        health = {
            "ok": checks["documents"] > 0
            and checks["versions"] > 0
            and checks["sections"] > 0
            and checks["orphan_versions"] == 0
            and checks["orphan_sections"] == 0
            and checks["invalid_embeddings"] == 0,
            "checks": checks,
        }
        print(json.dumps(health, ensure_ascii=False, indent=2))
    finally:
        with suppress(Exception):
            session.release()
        with suppress(Exception):
            pool.close()


if __name__ == "__main__":
    main()
