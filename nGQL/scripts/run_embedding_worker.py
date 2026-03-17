from __future__ import annotations

import asyncio
import logging

from app.embedding.worker import run_worker_forever


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_worker_forever())
