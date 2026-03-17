from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import legal_agent
from app.db.postgres import get_db_session
from app.db.repository import (
    append_chat_exchange,
    get_session_messages,
    get_session_memory,
    get_session_title,
    has_chatbot_query_permission,
    log_audit,
    normalize_uuid,
    update_session_memory,
    update_session_title,
)

router = APIRouter(prefix="/api/v1", tags=["chat"])

MAX_HISTORY_ITEMS: int = 50


class ChatRequest(BaseModel):
    user_id: str
    session_id: str
    message: str = Field(..., min_length=1, max_length=10_000)
    history: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("user_id", "session_id", mode="before")
    @classmethod
    def _must_be_non_empty(cls, v: str) -> str:
        v = str(v).strip()
        if not v:
            raise ValueError("Field must not be empty")
        return v

    @field_validator("history", mode="after")
    @classmethod
    def _cap_history(cls, v: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return v[-MAX_HISTORY_ITEMS:] if len(v) > MAX_HISTORY_ITEMS else v


class ChatResponse(BaseModel):
    reply: str
    sources: list[str]
    session_title: str = ""


def _generate_title(message: str) -> str:
    """Generate a short conversation title from the first user message."""
    # Use first 6 words of the message, stripped of punctuation
    import re
    cleaned = re.sub(r"[؟?!.،,]", " ", message).strip()
    words = cleaned.split()
    title = " ".join(words[:6])
    return title[:80] if title else "محادثة قانونية"


async def execute_chat_request(
    db: AsyncSession,
    *,
    user_id: str,
    session_id: str,
    message: str,
    request_history: list[dict[str, Any]],
) -> dict[str, object]:
    has_permission = await has_chatbot_query_permission(db, user_id)
    if not has_permission:
        await log_audit(
            db,
            user_id=user_id,
            action_code="assistant.query",
            entity_type="assistant",
            entity_id=session_id,
            outcome="denied",
            reason="Missing assistant.query permission",
            details={"source": "assistant-api"},
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")

    db_history = await get_session_messages(db, session_id, user_id)
    session_memory = await get_session_memory(db, session_id, user_id)
    combined_history = db_history + request_history
    agent_result = await legal_agent.run(
        message,
        combined_history,
        str(user_id),
        str(session_id),
        session_memory=session_memory,
    )

    reply = str(agent_result.get("reply", ""))
    sources_raw = agent_result.get("sources", [])
    sources = [str(item) for item in sources_raw] if isinstance(sources_raw, list) else []
    suggestions = agent_result.get("suggestions", [])
    retrieved_context = agent_result.get("retrieved_context", [])
    guardrails = agent_result.get("guardrails", {})
    memory_update = agent_result.get("memory_update", {})
    latency_ms = int(agent_result.get("latency_ms", 0))

    user_message_row, assistant_message_row = await append_chat_exchange(
        db,
        session_id=session_id,
        user_id=user_id,
        user_message=message,
        ai_reply=reply,
        sources=sources,
        retrieval_context=retrieved_context if isinstance(retrieved_context, list) else [],
        response_metadata={
            "suggestions": suggestions if isinstance(suggestions, list) else [],
            "guardrails": guardrails if isinstance(guardrails, dict) else {},
            "latencyMs": latency_ms,
        },
    )
    if isinstance(memory_update, dict) and memory_update:
        await update_session_memory(db, session_id, user_id, memory_update)

    current_title = await get_session_title(db, session_id) or ""
    if not current_title.strip():
        new_title = _generate_title(message)
        await update_session_title(db, session_id, new_title)
        current_title = new_title

    await log_audit(
        db,
        user_id=user_id,
        action_code="assistant.query",
        entity_type="assistant",
        entity_id=session_id,
        outcome="success",
        details={
            "source": "assistant-api",
            "sources": sources,
            "latencyMs": latency_ms,
            "guardrails": guardrails if isinstance(guardrails, dict) else {},
        },
    )

    return {
        "reply": reply,
        "sources": sources,
        "session_title": current_title,
        "userMessage": user_message_row,
        "assistantMessage": assistant_message_row,
        "suggestions": suggestions if isinstance(suggestions, list) else [],
        "guardrails": guardrails if isinstance(guardrails, dict) else {},
        "latencyMs": latency_ms,
    }


@router.post("/chat", response_model=ChatResponse)
async def chat_endpoint(
    payload: ChatRequest,
    db: AsyncSession = Depends(get_db_session),
) -> ChatResponse:
    try:
        user_id = normalize_uuid(payload.user_id)
        session_id = normalize_uuid(payload.session_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="user_id/session_id must be valid UUID") from exc

    try:
        request_history = [
            {"role": str(item.get("role", "user")), "content": str(item.get("content", ""))}
            for item in payload.history
            if isinstance(item, dict)
        ]
        result = await execute_chat_request(
            db,
            user_id=user_id,
            session_id=session_id,
            message=payload.message,
            request_history=request_history,
        )
        await db.commit()
        return ChatResponse(
            reply=str(result["reply"]),
            sources=[str(source) for source in result["sources"]],
            session_title=str(result["session_title"]),
        )
    except HTTPException:
        await db.rollback()
        raise
    except RuntimeError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to execute chat flow") from exc
