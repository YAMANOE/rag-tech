from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_permissions
from app.auth.schemas import Principal
from app.conflicts.engine import DETECTOR_VERSION, build_conflicts
from app.conflicts.repository import build_conflict_graph, list_conflicts, persist_conflicts
from app.db.postgres import get_db_session
from app.db.repository import log_audit

router = APIRouter(prefix="/api/v1/conflicts", tags=["conflicts"])


@router.get("")
async def get_conflicts(
    status_value: str | None = Query(default=None, alias="status"),
    severity: str | None = Query(default=None),
    conflict_type: str | None = Query(default=None, alias="type"),
    doc_slug: str | None = Query(default=None),
    _: Principal = Depends(require_permissions("conflict.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    conflicts = await list_conflicts(
        db,
        status=status_value,
        severity=severity,
        conflict_type=conflict_type,
        doc_slug=doc_slug,
    )
    return {"conflicts": conflicts, "total": len(conflicts)}


@router.get("/graph")
async def get_conflicts_graph(
    _: Principal = Depends(require_permissions("conflict.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    return await build_conflict_graph(db)


@router.post("/rebuild")
async def rebuild_conflicts(
    principal: Principal = Depends(require_permissions("conflict.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    if not set(principal.roles).intersection({"admin", "super_admin"}):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only admins can rebuild conflicts.")

    conflicts, metrics = build_conflicts()
    persisted = await persist_conflicts(
        db,
        conflicts=conflicts,
        detector_version=DETECTOR_VERSION,
        metrics=metrics,
    )
    await log_audit(
        db,
        user_id=principal.userId,
        action_code="conflicts.rebuild",
        entity_type="conflict_run",
        entity_id=str(persisted["runId"]),
        outcome="success",
        details={"conflicts": persisted["count"], "metrics": metrics},
    )
    await db.commit()
    return {"success": True, **persisted}
