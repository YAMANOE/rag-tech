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
    get_session_title,
    has_chatbot_query_permission,
    log_audit,
    normalize_uuid,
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

    has_permission = await has_chatbot_query_permission(db, user_id)
    if not has_permission:
        await log_audit(
            db,
            user_id=user_id,
            session_id=session_id,
            outcome="denied",
            reason="Missing chatbot.query permission",
        )
        await db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")

    try:
        db_history = await get_session_messages(db, session_id, user_id)
        request_history = [
            {"role": str(item.get("role", "user")), "content": str(item.get("content", ""))}
            for item in payload.history
            if isinstance(item, dict)
        ]

        combined_history = db_history + request_history
        agent_result = await legal_agent.run(
            payload.message,
            combined_history,
            str(user_id),
            str(session_id),
        )

        reply = str(agent_result.get("reply", ""))
        sources_raw = agent_result.get("sources", [])
        sources = [str(item) for item in sources_raw] if isinstance(sources_raw, list) else []

        await append_chat_exchange(
            db,
            session_id=session_id,
            user_id=user_id,
            user_message=payload.message,
            ai_reply=reply,
        )

        # Auto-name the conversation from the first user message
        current_title = await get_session_title(db, session_id) or ""
        if not current_title.strip():
            new_title = _generate_title(payload.message)
            await update_session_title(db, session_id, new_title)
            current_title = new_title

        await log_audit(db, user_id=user_id, session_id=session_id, outcome="success")
        await db.commit()

        return ChatResponse(reply=reply, sources=sources, session_title=current_title)
    except HTTPException:
        raise
    except RuntimeError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to execute chat flow") from exc
