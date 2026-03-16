from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_principal, require_permissions
from app.auth.schemas import Principal
from app.db.postgres import get_db_session
from app.db.repository import (
    assert_session_owner,
    create_session,
    delete_session,
    get_session_messages_for_ui,
    list_user_sessions,
    log_audit,
)
from app.api.chat import execute_chat_request

router = APIRouter(prefix="/api/v1/assistant", tags=["assistant"])


class SessionCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=255)


class AssistantChatRequest(BaseModel):
    sessionId: str
    message: str = Field(..., min_length=1, max_length=10_000)


@router.get("/sessions")
async def list_sessions(
    principal: Principal = Depends(require_permissions("assistant.query")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, list[dict]]:
    return {"sessions": await list_user_sessions(db, principal.userId)}


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
async def create_session_endpoint(
    payload: SessionCreateRequest,
    principal: Principal = Depends(require_permissions("assistant.query")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    session_id = await create_session(db, principal.userId, payload.title, channel="web")
    await log_audit(
        db,
        user_id=principal.userId,
        action_code="assistant.session.create",
        entity_type="assistant_session",
        entity_id=session_id,
        outcome="success",
    )
    await db.commit()
    return {"sessionId": session_id}


@router.get("/sessions/{session_id}/messages")
async def list_session_messages(
    session_id: str,
    principal: Principal = Depends(require_permissions("assistant.query")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, list[dict]]:
    if not await assert_session_owner(db, session_id, principal.userId):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
    return {"messages": await get_session_messages_for_ui(db, session_id, principal.userId)}


@router.delete("/sessions/{session_id}")
async def delete_session_endpoint(
    session_id: str,
    principal: Principal = Depends(require_permissions("assistant.query")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, bool]:
    if not await delete_session(db, session_id, principal.userId):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
    await log_audit(
        db,
        user_id=principal.userId,
        action_code="assistant.session.delete",
        entity_type="assistant_session",
        entity_id=session_id,
        outcome="success",
    )
    await db.commit()
    return {"success": True}


@router.post("/chat")
async def assistant_chat(
    payload: AssistantChatRequest,
    principal: Principal = Depends(require_permissions("assistant.query")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    if not await assert_session_owner(db, payload.sessionId, principal.userId):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")

    result = await execute_chat_request(
        db,
        user_id=principal.userId,
        session_id=payload.sessionId,
        message=payload.message,
        request_history=[],
    )
    await db.commit()
    return result
