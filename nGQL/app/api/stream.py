from __future__ import annotations

import asyncio
import json
import logging
from typing import AsyncGenerator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select

from app.db.models import AuditLog, User
from app.db.postgres import AsyncSessionLocal

router = APIRouter(prefix="/api/v1/stream", tags=["stream"])

# Global queue for capturing logs from the custom handler
log_queue: asyncio.Queue[dict] = asyncio.Queue()


class QueueLogHandler(logging.Handler):
    """Custom logging handler that pushes formatted logs into an async queue."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            log_entry = self.format(record)
            # Use call_soon_threadsafe if logging might come from other threads
            loop = asyncio.get_running_loop()
            loop.call_soon_threadsafe(
                log_queue.put_nowait,
                {"type": "app_log", "level": record.levelname, "content": log_entry},
            )
        except (RuntimeError, asyncio.QueueFull):
            pass


@router.get("/logs")
async def stream_logs() -> StreamingResponse:
    """SSE endpoint that streams both application logs and new database audit logs."""

    async def event_generator() -> AsyncGenerator[str, None]:
        # Track the last audit ID seen to avoid duplicates
        last_audit_id = 0

        # Send an immediate event so clients/tests can verify the stream quickly.
        yield "event: heartbeat\ndata: {\"type\":\"heartbeat\",\"status\":\"ok\"}\n\n"

        # Bootstrapping: get the current max ID
        async with AsyncSessionLocal() as session:
            stmt = select(AuditLog.audit_log_id).order_by(desc(AuditLog.audit_log_id)).limit(1)
            result = await session.execute(stmt)
            res = result.scalar_one_or_none()
            if res:
                last_audit_id = res
        
        last_heartbeat = asyncio.get_event_loop().time()

        while True:
            # 1. Drain any pending application logs from the queue
            while not log_queue.empty():
                try:
                    msg = log_queue.get_nowait()
                    yield f"event: log\ndata: {json.dumps(msg)}\n\n"
                    log_queue.task_done()
                except asyncio.QueueEmpty:
                    break

            # 2. Poll for new audit logs in the database
            async with AsyncSessionLocal() as session:
                try:
                    # Query for new logs joined with user email for better display
                    audit_stmt = (
                        select(
                            AuditLog.audit_log_id,
                            AuditLog.action_code,
                            AuditLog.outcome,
                            AuditLog.event_timestamp,
                            User.email,
                        )
                        .outerjoin(User, AuditLog.actor_user_id == User.user_id)
                        .where(AuditLog.audit_log_id > last_audit_id)
                        .order_by(AuditLog.audit_log_id.asc())
                        .limit(20)
                    )
                    audit_result = await session.execute(audit_stmt)
                    rows = audit_result.all()

                    for row_id, code, outcome, ts, email in rows:
                        last_audit_id = max(last_audit_id, row_id)
                        payload = {
                            "type": "audit",
                            "id": row_id,
                            "action": code,
                            "actor": email or "system",
                            "outcome": outcome,
                            "timestamp": ts.isoformat() if ts else None,
                        }
                        yield f"event: audit\ndata: {json.dumps(payload)}\n\n"
                except Exception as exc:
                    logging.error("SSE audit poll failed: %s", exc)

            # 3. Heartbeat & wait before next poll
            now = asyncio.get_event_loop().time()
            if now - last_heartbeat > 5:
                yield ": heartbeat\n\n"
                last_heartbeat = now
            
            await asyncio.sleep(2)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
