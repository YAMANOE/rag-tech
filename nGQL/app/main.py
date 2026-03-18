from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.audit import router as audit_router
from app.api.auth import router as auth_router
from app.api.authz_middleware import authz_middleware
from app.api.chat import router as chat_router
from app.api.conflicts import router as conflicts_router
from app.api.dashboard import router as dashboard_router
from app.api.legislation import router as legislation_router
from app.api.sessions import router as sessions_router
from app.api.stream import QueueLogHandler, router as stream_router
from app.api.upload import router as upload_router
from app.api.users import router as users_router
from app.api.v2_amendment_impact import router as v2_amendment_impact_router
from app.api.v2_conflicts import router as v2_conflicts_router
from app.api.v2_drafting import router as v2_drafting_router
from app.api.v2_obligations import router as v2_obligations_router
from app.api.v2_simulations import router as v2_simulations_router
from app.api.v2_time_machine import router as v2_time_machine_router
from app.core.config import settings
from app.db.postgres import AsyncSessionLocal
from app.db.schema_sync import sync_runtime_schema
from app.nebula.schema_init import init_nebula_schema

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Add custom handler to the root logger to capture all logs for the SSE stream
_stream_handler = QueueLogHandler()
_stream_handler.setFormatter(logging.Formatter("%(name)s: %(message)s"))
logging.getLogger().addHandler(_stream_handler)

@asynccontextmanager
async def lifespan(_: FastAPI):
    async with AsyncSessionLocal() as session:
        await sync_runtime_schema(session)
        await session.commit()
        logger.info("Runtime schema synchronization completed.")

    logger.info("Initializing NebulaGraph schema for space '%s'", settings.nebula_space)
    try:
        init_nebula_schema()
        logger.info("NebulaGraph schema initialization completed.")
    except Exception as exc:
        logger.warning(
            "NebulaGraph is unavailable during startup. API will continue without graph init. "
            "Start Nebula and rerun schema init later. Error: %s",
            exc,
        )
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.middleware("http")(authz_middleware)

# CORS — allow Next.js frontend in dev and Docker
app.add_middleware(
    CORSMiddleware,  # ty: ignore[invalid-argument-type]
    allow_origins=settings.allowed_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(sessions_router)
app.include_router(users_router)
app.include_router(audit_router)
app.include_router(conflicts_router)
app.include_router(dashboard_router)
app.include_router(upload_router)
app.include_router(legislation_router)
app.include_router(stream_router)
app.include_router(v2_amendment_impact_router)
app.include_router(v2_time_machine_router)
app.include_router(v2_obligations_router)
app.include_router(v2_conflicts_router)
app.include_router(v2_drafting_router)
app.include_router(v2_simulations_router)


@app.get("/health")
async def health() -> dict[str, object]:
    pg_status = "ok"
    nebula_status = "ok"

    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        pg_status = "unavailable"

    try:
        from app.nebula.retrieval import _connect_pool, _open_session
        pool = _connect_pool()
        session = _open_session(pool)
        session.release()
    except Exception:
        nebula_status = "unavailable"

    overall = "ok" if pg_status == "ok" and nebula_status == "ok" else "degraded"
    return {
        "status": overall,
        "services": {
            "postgres": pg_status,
            "nebula": nebula_status,
        },
    }
