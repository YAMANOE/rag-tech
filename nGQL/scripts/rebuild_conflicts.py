from __future__ import annotations

import asyncio
import json

from app.conflicts.engine import DETECTOR_VERSION, build_conflicts
from app.conflicts.repository import persist_conflicts
from app.db.postgres import AsyncSessionLocal
from app.db.schema_sync import sync_runtime_schema


async def main() -> None:
    async with AsyncSessionLocal() as session:
        await sync_runtime_schema(session)
        conflicts, metrics = build_conflicts()
        persisted = await persist_conflicts(
            session,
            conflicts=conflicts,
            detector_version=DETECTOR_VERSION,
            metrics=metrics,
        )
        await session.commit()

    print(json.dumps({"conflicts": persisted, "metrics": metrics}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
