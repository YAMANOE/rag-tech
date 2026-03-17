from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.authz_middleware import authz_middleware
from app.api.chat import router as chat_router
from app.api.legislation import router as legislation_router
from app.api.stream import QueueLogHandler, router as stream_router
from app.api.upload import router as upload_router
from app.core.config import settings
from app.nebula.schema_init import init_nebula_schema

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Add custom handler to the root logger to capture all logs for the SSE stream
_stream_handler = QueueLogHandler()
_stream_handler.setFormatter(logging.Formatter("%(name)s: %(message)s"))
logging.getLogger().addHandler(_stream_handler)

@asynccontextmanager
async def lifespan(_: FastAPI):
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
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)
app.include_router(upload_router)
app.include_router(legislation_router)
app.include_router(stream_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}

