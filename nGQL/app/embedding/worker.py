from __future__ import annotations

import asyncio
import logging

from app.core.config import settings
from app.db.postgres import AsyncSessionLocal
from app.embedding.provider import embed_documents, validate_embedding_provider
from app.embedding.repository import (
    claim_embedding_jobs,
    mark_embedding_jobs_completed,
    mark_embedding_jobs_failed,
)
from app.nebula.ingest import update_passage_embeddings

logger = logging.getLogger(__name__)


async def process_embedding_jobs_once() -> int:
    async with AsyncSessionLocal() as session:
        jobs = await claim_embedding_jobs(session, limit=settings.background_embed_batch_size)
        await session.commit()

    if not jobs:
        return 0

    try:
        model_name, vectors = await embed_documents(
            [str(job["normalized_text"]) for job in jobs],
            batch_size=settings.background_embed_batch_size,
            min_interval_seconds=settings.background_embed_min_interval_seconds,
            timeout_seconds=settings.embedding_job_batch_timeout_seconds,
        )
        updates = [
            {
                "passage_id": str(job["passage_id"]),
                "embedding": vector,
                "embedding_model": model_name,
            }
            for job, vector in zip(jobs, vectors, strict=False)
        ]
        await asyncio.to_thread(update_passage_embeddings, updates)
        async with AsyncSessionLocal() as session:
            await mark_embedding_jobs_completed(
                session,
                completed=[
                    {
                        "passage_id": str(job["passage_id"]),
                        "content_hash": str(job["content_hash"]),
                        "embedding_model": model_name,
                    }
                    for job in jobs
                ],
            )
            await session.commit()
        return len(jobs)
    except Exception as exc:
        logger.warning("Embedding worker batch failed: %s", exc)
        async with AsyncSessionLocal() as session:
            await mark_embedding_jobs_failed(
                session,
                failed_jobs=jobs,
                error_message=str(exc),
            )
            await session.commit()
        return 0


async def run_worker_forever() -> None:
    model_name = await validate_embedding_provider()
    if model_name:
        logger.info("Embedding worker validated model '%s'", model_name)
    else:
        logger.warning("Embedding worker could not validate any embedding model at startup; running in retry mode.")

    while True:
        processed = await process_embedding_jobs_once()
        if processed == 0:
            await asyncio.sleep(settings.embedding_job_poll_seconds)
