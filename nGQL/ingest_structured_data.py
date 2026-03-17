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
    parser.add_argument(
        "--embedding-min-interval-seconds",
        dest="embedding_min_interval_seconds",
        type=float,
        default=4.0,
        help="Minimum delay between embedding API calls in seconds (default: 4.0)",
    )
    parser.add_argument(
        "--embedding-batch-size",
        dest="embedding_batch_size",
        type=int,
        default=8,
        help="Number of section texts per embedding request (default: 8)",
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    default_structured_dir = root / "extracting_data" / "data" / "structured"
    target_path = Path(args.structured_dir).resolve() if args.structured_dir else default_structured_dir

    await asyncio.to_thread(init_nebula_schema)

    ingestor = StructuredGraphIngestor(
        embedding_batch_size=args.embedding_batch_size,
        embedding_min_interval_seconds=args.embedding_min_interval_seconds,
    )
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
            "embedding_min_interval_seconds": args.embedding_min_interval_seconds,
            "embedding_batch_size": args.embedding_batch_size,
        }
    )
    print(result)


if __name__ == "__main__":
    asyncio.run(_amain())
