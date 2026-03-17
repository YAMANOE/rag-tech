from __future__ import annotations

import json
from typing import AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_principal, require_permissions
from app.auth.schemas import Principal
from app.db.postgres import AsyncSessionLocal, get_db_session
from app.db.repository import (
    append_chat_exchange,
    assert_session_owner,
    create_session,
    delete_session,
    get_session_memory,
    get_session_messages,
    get_session_messages_for_ui,
    get_session_title,
    list_user_sessions,
    log_audit,
    update_session_memory,
    update_session_title,
)
from app.api.chat import _generate_title, execute_chat_request
from app.agent.graph import legal_agent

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


@router.post("/chat/stream")
async def assistant_chat_stream(
    payload: AssistantChatRequest,
    principal: Principal = Depends(require_permissions("assistant.query")),
    db: AsyncSession = Depends(get_db_session),
) -> StreamingResponse:
    if not await assert_session_owner(db, payload.sessionId, principal.userId):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")

    async def event_stream() -> AsyncGenerator[bytes, None]:
        final_payload: dict[str, object] | None = None

        db_history = await get_session_messages(db, payload.sessionId, principal.userId)
        session_memory = await get_session_memory(db, payload.sessionId, principal.userId)

        async for event in legal_agent.stream(
            payload.message,
            db_history,
            principal.userId,
            payload.sessionId,
            session_memory=session_memory,
        ):
            event_type = str(event.get("type", "message"))
            if event_type == "done":
                final_payload = event
            yield (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8")

        if final_payload is None:
            error_payload = {"type": "error", "message": "Assistant stream ended unexpectedly."}
            yield (json.dumps(error_payload, ensure_ascii=False) + "\n").encode("utf-8")
            return

        async with AsyncSessionLocal() as write_session:
            sources_raw = final_payload.get("sources", [])
            sources = [str(item) for item in sources_raw] if isinstance(sources_raw, list) else []
            suggestions = final_payload.get("suggestions", [])
            retrieved_context = final_payload.get("retrievedContext", [])
            guardrails = final_payload.get("guardrails", {})
            memory_update = final_payload.get("memoryUpdate", {})
            latency_ms = int(final_payload.get("latencyMs", 0))
            reply = str(final_payload.get("reply", ""))

            user_message_row, assistant_message_row = await append_chat_exchange(
                write_session,
                session_id=payload.sessionId,
                user_id=principal.userId,
                user_message=payload.message,
                ai_reply=reply,
                sources=sources,
                retrieval_context=retrieved_context if isinstance(retrieved_context, list) else [],
                response_metadata={
                    "suggestions": suggestions if isinstance(suggestions, list) else [],
                    "guardrails": guardrails if isinstance(guardrails, dict) else {},
                    "latencyMs": latency_ms,
                    "streamMode": "ndjson",
                },
            )

            if isinstance(memory_update, dict) and memory_update:
                await update_session_memory(write_session, payload.sessionId, principal.userId, memory_update)

            current_title = await get_session_title(write_session, payload.sessionId) or ""
            if not current_title.strip():
                current_title = _generate_title(payload.message)
                await update_session_title(write_session, payload.sessionId, current_title)

            await log_audit(
                write_session,
                user_id=principal.userId,
                action_code="assistant.query.stream",
                entity_type="assistant",
                entity_id=payload.sessionId,
                outcome="success",
                details={
                    "source": "assistant-stream-api",
                    "sources": sources,
                    "latencyMs": latency_ms,
                    "guardrails": guardrails if isinstance(guardrails, dict) else {},
                },
            )
            await write_session.commit()

            persisted = {
                "type": "persisted",
                "sessionTitle": current_title,
                "userMessage": user_message_row,
                "assistantMessage": assistant_message_row,
                "suggestions": suggestions if isinstance(suggestions, list) else [],
                "guardrails": guardrails if isinstance(guardrails, dict) else {},
                "latencyMs": latency_ms,
            }
            yield (json.dumps(persisted, ensure_ascii=False) + "\n").encode("utf-8")

    return StreamingResponse(event_stream(), media_type="application/x-ndjson")
