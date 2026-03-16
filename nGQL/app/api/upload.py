"""
Upload API — handles PDF / JSON file upload, runs the extraction pipeline,
and ingests the results into NebulaGraph.

Route: POST /api/v1/regulations/upload
"""
from __future__ import annotations

import asyncio
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

import pdfplumber
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status
from loguru import logger
from pydantic import BaseModel

from app.auth.dependencies import require_permissions
from app.auth.schemas import Principal

router = APIRouter(prefix="/api/v1", tags=["upload"])

# Maximum upload size (20 MB)
MAX_FILE_SIZE_BYTES: int = 20 * 1024 * 1024
ALLOWED_EXTENSIONS: set[str] = {".pdf", ".json"}


# ── Response models ──────────────────────────────────────────────────────────

class UploadResponse(BaseModel):
    """Returned on successful upload + processing."""
    success: bool
    doc_slug: str
    message: str
    section_count: int = 0
    entity_count: int = 0
    relationship_count: int = 0


class UploadErrorResponse(BaseModel):
    detail: str


# ── Helpers ──────────────────────────────────────────────────────────────────

def _extract_text_from_pdf(pdf_path: Path) -> str:
    """Extract all text from a PDF file using pdfplumber."""
    pages_text: list[str] = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                pages_text.append(text)
    return "\n\n".join(pages_text)


def _slugify_filename(filename: str) -> str:
    """Convert a filename into a safe doc_slug."""
    stem = Path(filename).stem
    slug = stem.lower().replace(" ", "-").replace("_", "-")
    # Remove non-ASCII-safe characters but keep Arabic
    clean = "".join(c for c in slug if c.isalnum() or c in "-")
    return clean or "uploaded-doc"


def _run_pipeline_sync(
    doc_slug: str,
    raw_text: str,
    source_file: str,
) -> dict[str, Any]:
    """
    Run the extraction pipeline stages (clean → structure → validate)
    in-process and return a summary.

    This imports the extracting_data pipeline modules. They expect
    the project root on sys.path.
    """
    import sys

    # Add extracting_data root to path so its internal imports resolve
    extracting_data_root = Path(__file__).resolve().parents[2].parent / "extracting_data"
    extracting_data_str = str(extracting_data_root)
    if extracting_data_str not in sys.path:
        sys.path.insert(0, extracting_data_str)

    from config.settings import Settings as PipelineSettings  # ty: ignore[unresolved-import]
    from pipeline.cleaner import ArabicTextCleaner  # ty: ignore[unresolved-import]
    from pipeline.structurer import LegislationStructurer  # ty: ignore[unresolved-import]
    from pipeline.validator import PipelineValidator  # ty: ignore[unresolved-import]

    pipe_settings = PipelineSettings()
    pipe_settings.ensure_directories()

    cleaner = ArabicTextCleaner(pipe_settings)
    structurer = LegislationStructurer(pipe_settings)
    validator = PipelineValidator(pipe_settings)

    # Stage 1: Clean
    logger.info(f"[Upload Pipeline] Cleaning text for {doc_slug} ({len(raw_text)} chars)")
    clean_output = cleaner.clean(raw_text, doc_slug=doc_slug, source_file=source_file)

    # Stage 2: Structure — we need a parsed_doc dict
    # Build a minimal parsed_doc since we don't have HTML
    from pipeline.parser import ParsedSection  # ty: ignore[unresolved-import]
    from models.schema import SectionType  # ty: ignore[unresolved-import]

    # Split raw text into sections by double-newline as a simple heuristic
    paragraphs = [p.strip() for p in raw_text.split("\n\n") if p.strip()]
    parsed_sections: list[ParsedSection] = []
    for i, para in enumerate(paragraphs, start=1):
        ps = ParsedSection(
            section_type=SectionType.ARTICLE if i > 1 else SectionType.PREAMBLE,
            section_number=str(i) if i > 1 else None,
            section_label=f"مادة {i}" if i > 1 else "الديباجة",
            raw_text=para,
            display_order=i,
            parent_order=None,
        )
        parsed_sections.append(ps)

    parsed_doc: dict[str, Any] = {
        "doc_slug": doc_slug,
        "source_url": "",
        "raw_text": raw_text,
        "metadata": {
            "title_ar": doc_slug,
            "doc_type": "uploaded",
        },
        "sections": parsed_sections,
        "parse_notes": ["Uploaded via PDF — sections split by paragraphs"],
    }

    logger.info(f"[Upload Pipeline] Structuring {doc_slug} ({len(parsed_sections)} sections)")
    result = structurer.structure(parsed_doc, clean_output)

    # Stage 3: Validate
    val_results = validator.validate(result)
    result.validation_results = val_results

    return result.summary() if hasattr(result, "summary") else {
        "success": True,
        "doc_slug": doc_slug,
        "section_count": len(result.sections),
        "entity_count": len(result.entities),
        "relationship_count": len(result.relationships),
    }


async def _run_ingestion(doc_slug: str) -> None:
    """
    Trigger NebulaGraph ingestion for the newly structured document.
    Runs in a thread pool to avoid blocking the event loop.
    """
    try:
        from app.nebula.ingest import StructuredGraphIngestor
        from app.conflicts.engine import DETECTOR_VERSION, build_conflicts
        from app.conflicts.repository import persist_conflicts
        from app.db.postgres import AsyncSessionLocal

        ingestor = StructuredGraphIngestor()

        # Find the structured docs directory
        import sys
        extracting_data_root = Path(__file__).resolve().parents[2].parent / "extracting_data"
        if str(extracting_data_root) not in sys.path:
            sys.path.insert(0, str(extracting_data_root))

        from config.settings import Settings as PipelineSettings  # ty: ignore[unresolved-import]
        pipe_settings = PipelineSettings()
        structured_dir = str(pipe_settings.STRUCTURED_DOCS_DIR)

        logger.info(f"[Upload Pipeline] Ingesting from {structured_dir} into NebulaGraph")
        await asyncio.to_thread(
            ingestor.ingest_directory, structured_dir, None
        )
        conflicts, metrics = await asyncio.to_thread(build_conflicts)
        async with AsyncSessionLocal() as session:
            await persist_conflicts(
                session,
                conflicts=conflicts,
                detector_version=DETECTOR_VERSION,
                metrics=metrics,
            )
            await session.commit()
        logger.success(f"[Upload Pipeline] Ingestion complete for {doc_slug}")
    except Exception as exc:
        logger.error(f"[Upload Pipeline] Ingestion failed for {doc_slug}: {exc}")


# ── Route ────────────────────────────────────────────────────────────────────

@router.post(
    "/regulations/upload",
    response_model=UploadResponse,
    responses={
        400: {"model": UploadErrorResponse},
        413: {"model": UploadErrorResponse},
        500: {"model": UploadErrorResponse},
    },
)
async def upload_regulation(
    file: UploadFile = File(..., description="PDF or JSON file to process"),
    _: Principal = Depends(require_permissions("regulation.upload")),
) -> UploadResponse:
    """
    Upload a PDF or JSON file containing legislation text.

    The file is processed through the extraction pipeline:
    1. Text extraction (PDF → plain text)
    2. Arabic text cleaning + normalization
    3. Structuring (sections, entities, topics, relationships)
    4. Validation
    5. Ingestion into NebulaGraph (async, non-blocking)
    """
    # ── Validate file ────────────────────────────────────────────────────
    if not file.filename:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No filename provided.")

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Unsupported file type '{ext}'. Allowed: {', '.join(ALLOWED_EXTENSIONS)}",
        )

    # Read into memory (with size check)
    contents = await file.read()
    if len(contents) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"File too large ({len(contents)} bytes). Max: {MAX_FILE_SIZE_BYTES} bytes.",
        )

    doc_slug = _slugify_filename(file.filename)

    # ── Extract text ─────────────────────────────────────────────────────
    try:
        if ext == ".pdf":
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                tmp.write(contents)
                tmp_path = Path(tmp.name)
            try:
                raw_text = _extract_text_from_pdf(tmp_path)
            finally:
                tmp_path.unlink(missing_ok=True)
        else:
            # JSON file — extract text from the structured data
            data = json.loads(contents.decode("utf-8"))
            if isinstance(data, dict):
                raw_text = data.get("text", data.get("content", json.dumps(data, ensure_ascii=False)))
            else:
                raw_text = json.dumps(data, ensure_ascii=False)
    except Exception as exc:
        logger.error(f"[Upload] Text extraction failed: {exc}")
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Failed to extract text from file: {exc}",
        ) from exc

    if not raw_text.strip():
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Extracted text is empty. The file may not contain readable text.",
        )

    # ── Run pipeline ─────────────────────────────────────────────────────
    try:
        summary = await asyncio.to_thread(
            _run_pipeline_sync, doc_slug, raw_text, file.filename or ""
        )
    except Exception as exc:
        logger.error(f"[Upload] Pipeline failed for {doc_slug}: {exc}")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            f"Pipeline processing failed: {exc}",
        ) from exc

    # ── Trigger ingestion (fire-and-forget) ──────────────────────────────
    asyncio.create_task(_run_ingestion(doc_slug))

    return UploadResponse(
        success=True,
        doc_slug=doc_slug,
        message=f"Document '{doc_slug}' processed successfully. Ingestion to graph database started.",
        section_count=summary.get("section_count", 0) if isinstance(summary, dict) else 0,
        entity_count=summary.get("entity_count", 0) if isinstance(summary, dict) else 0,
        relationship_count=summary.get("relationship_count", 0) if isinstance(summary, dict) else 0,
    )
