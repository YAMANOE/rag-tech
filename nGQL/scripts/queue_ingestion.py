from __future__ import annotations

import argparse

from tasks.etl_tasks import ingest_structured


def main() -> None:
    parser = argparse.ArgumentParser(description="Queue structured ingestion using Celery")
    parser.add_argument("--structured-dir", required=True)
    parser.add_argument("--max-documents", type=int, default=0)
    args = parser.parse_args()

    task = ingest_structured.delay(args.structured_dir, args.max_documents)
    print({"task_id": task.id, "status": "queued"})


if __name__ == "__main__":
    main()
