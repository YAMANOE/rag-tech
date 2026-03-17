from __future__ import annotations

import argparse
import json

from app.embedding.repository import requeue_embedding_jobs_sync


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Requeue background embedding jobs.")
    parser.add_argument("--doc-slug", default="", help="Optional doc_slug scope for requeueing jobs")
    parser.add_argument(
        "--completed-only",
        action="store_true",
        help="Only requeue jobs that were previously completed",
    )
    args = parser.parse_args()

    updated = requeue_embedding_jobs_sync(
        doc_slug=args.doc_slug.strip() or None,
        completed_only=args.completed_only,
    )
    print(
        json.dumps(
            {
                "success": True,
                "doc_slug": args.doc_slug.strip() or None,
                "completed_only": bool(args.completed_only),
                "jobs_requeued": updated,
            },
            ensure_ascii=False,
        )
    )
