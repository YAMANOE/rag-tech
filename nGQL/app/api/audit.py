from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_permissions
from app.auth.schemas import Principal
from app.db.postgres import get_db_session
from app.db.repository import list_audit_logs

router = APIRouter(prefix="/api/v1", tags=["audit"])


@router.get("/audit-logs")
async def get_audit_logs(
    _: Principal = Depends(require_permissions("audit.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, list[dict]]:
    return {"logs": await list_audit_logs(db)}
