from __future__ import annotations

from tasks.celery_app import celery_app
from app.nebula.ingest import StructuredGraphIngestor


@celery_app.task(name="etl.ingest_structured")
def ingest_structured(structured_dir: str, max_documents: int = 0) -> dict:
    ingestor = StructuredGraphIngestor()
    max_docs = None if max_documents <= 0 else max_documents
    return ingestor.ingest_directory(structured_dir, max_docs)
