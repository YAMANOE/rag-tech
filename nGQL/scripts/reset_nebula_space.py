from __future__ import annotations

import argparse

from nebula3.Config import Config
from nebula3.gclient.net import ConnectionPool

from app.core.config import settings
from app.nebula.schema_init import init_nebula_schema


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
        try:
            session = pool.get_session(username, password)
            if session is not None:
                return session
        except Exception:
            continue
    raise RuntimeError("Failed to authenticate with NebulaGraph")


def _exec(session, command: str) -> str:
    result = session.execute(command)
    if result.is_succeeded():
        return ""
    error = result.error_msg()
    return error.decode("utf-8", errors="ignore") if isinstance(error, bytes) else str(error)


def main() -> None:
    parser = argparse.ArgumentParser(description="Reset NebulaGraph space used for embeddings and GraphRAG")
    parser.add_argument("--space", default=settings.nebula_space, help="Nebula space name")
    parser.add_argument(
        "--no-recreate",
        action="store_true",
        help="Drop space without re-creating schema",
    )
    args = parser.parse_args()

    pool = _connect()
    session = _open_session(pool)

    try:
        drop_err = _exec(session, f"DROP SPACE IF EXISTS {args.space};")
        if drop_err and "not existed" not in drop_err.lower() and "not exist" not in drop_err.lower():
            raise RuntimeError(f"Failed to drop space '{args.space}': {drop_err}")

        if args.no_recreate:
            print({"space": args.space, "dropped": True, "recreated": False})
            return

        init_nebula_schema()
        print({"space": args.space, "dropped": True, "recreated": True})
    finally:
        try:
            session.release()
        except Exception:
            pass
        pool.close()


if __name__ == "__main__":
    main()
