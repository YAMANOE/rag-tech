from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from app.nebula.ingest import StructuredGraphIngestor
from app.nebula.schema_init import init_nebula_schema


async def _amain() -> None:
    parser = argparse.ArgumentParser(description="Ingest extracting_data structured JSON into NebulaGraph")
    parser.add_argument(
        "--structured-dir",
        dest="structured_dir",
        default="",
        help="Path to extracting_data/data/structured (defaults to workspace path)",
    )
    parser.add_argument(
        "--max-documents",
        dest="max_documents",
        type=int,
        default=0,
        help="Maximum number of documents to ingest in this run (default: 0 = all)",
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    default_structured_dir = root / "extracting_data" / "data" / "structured"
    target_path = Path(args.structured_dir).resolve() if args.structured_dir else default_structured_dir

    await asyncio.to_thread(init_nebula_schema)

    ingestor = StructuredGraphIngestor()
    max_documents = args.max_documents if args.max_documents and args.max_documents > 0 else None
    result = await asyncio.to_thread(
        ingestor.ingest_directory,
        str(target_path),
        max_documents,
    )

    print("Nebula ingestion completed.")
    print(
        {
            "structured_dir": str(target_path),
            "max_documents": max_documents,
            "embedding_mode": "background_jobs",
        }
    )
    print(result)


if __name__ == "__main__":
    asyncio.run(_amain())
