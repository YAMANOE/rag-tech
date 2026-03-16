from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from app.conflicts.engine import DETECTOR_VERSION, build_conflicts
from app.conflicts.repository import persist_conflicts
from app.db.postgres import AsyncSessionLocal
from app.db.schema_sync import sync_runtime_schema
from app.nebula.ingest import StructuredGraphIngestor
from app.nebula.schema_init import init_nebula_schema


def resolve_dataset_path(dataset: str) -> Path:
    repo_root = Path(__file__).resolve().parents[2]
    if dataset == "sample":
        return repo_root / "tests" / "fixtures" / "structured_seed"
    if dataset == "full":
        return repo_root / "extracting_data" / "data" / "structured"
    return Path(dataset).expanduser().resolve()


async def main() -> None:
    parser = argparse.ArgumentParser(description="Bootstrap local RegTech data.")
    parser.add_argument("--dataset", default="sample", help="sample, full, or an explicit structured dataset path")
    parser.add_argument("--max-documents", type=int, default=0, help="0 means all documents")
    args = parser.parse_args()

    dataset_path = resolve_dataset_path(args.dataset)
    if not dataset_path.exists():
        raise SystemExit(f"Dataset path does not exist: {dataset_path}")

    async with AsyncSessionLocal() as session:
        await sync_runtime_schema(session)
        await session.commit()

    init_nebula_schema()

    ingestor = StructuredGraphIngestor()
    max_documents = None if args.max_documents <= 0 else args.max_documents
    counters = ingestor.ingest_directory(str(dataset_path), max_documents=max_documents)

    conflicts, metrics = build_conflicts()
    async with AsyncSessionLocal() as session:
        persisted = await persist_conflicts(
            session,
            conflicts=conflicts,
            detector_version=DETECTOR_VERSION,
            metrics=metrics,
            scope=args.dataset,
        )
        await session.commit()

    print(
        json.dumps(
            {
                "dataset": str(dataset_path),
                "ingestion": counters,
                "conflicts": persisted,
                "metrics": metrics,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
