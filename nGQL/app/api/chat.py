from __future__ import annotations

import hashlib
import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import legal_agent
from app.core.cache import cache_get_json, cache_set_json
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
    resources: list[dict[str, str]] = Field(default_factory=list)
    session_title: str = ""


def _detect_language(text: str) -> str:
    if re.search(r"[\u0600-\u06FF]", text):
        return "ar"
    if re.search(r"[A-Za-z]", text):
        return "en"
    return "ar"


def _clean_title_text(text: str) -> str:
    cleaned = " ".join(str(text).strip().split())
    return cleaned.strip(".,:;!?؟،-—")


def _generate_title(first_message: str, first_reply: str) -> str:
    """Generate a concise session title from first user question and first assistant answer."""
    lang = _detect_language(first_message)
    message_clean = _clean_title_text(first_message)
    reply_clean = _clean_title_text(first_reply)

    if lang == "en":
        if message_clean:
            return message_clean[:72]
        if reply_clean:
            return reply_clean[:72]
        return "New conversation"

    if message_clean:
        return message_clean[:72]
    if reply_clean:
        return reply_clean[:72]
    return "محادثة جديدة"


def _normalize_cache_text(value: str) -> str:
    return " ".join(value.strip().lower().split())


def _message_cache_key(message: str, user_id: str) -> str:
    user_part = _normalize_cache_text(user_id)
    message_part = _normalize_cache_text(message)
    payload = f"{user_part}::{message_part}"
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return f"chat:reply:{digest}"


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
    request: Request,
    payload: ChatRequest,
    db: AsyncSession = Depends(get_db_session),
) -> ChatResponse:
    try:
        user_id = normalize_uuid(payload.user_id)
        session_id = normalize_uuid(payload.session_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="user_id/session_id must be valid UUID") from exc

<<<<<<< HEAD
=======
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

    authenticated_user_id = str(getattr(request.state, "auth_user_id", "")).strip()
    if authenticated_user_id and authenticated_user_id != str(user_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Token/user mismatch")

>>>>>>> origin/khaled
    try:
        request_history = [
            {"role": str(item.get("role", "user")), "content": str(item.get("content", ""))}
            for item in payload.history
            if isinstance(item, dict)
        ]
<<<<<<< HEAD
        result = await execute_chat_request(
=======

        combined_history = db_history + request_history
        cache_key = _message_cache_key(payload.message, str(user_id))
        cached = await cache_get_json(cache_key)
        if cached:
            agent_result = cached
        else:
            agent_result = await legal_agent.run(
                payload.message,
                combined_history,
                str(user_id),
                str(session_id),
            )
            await cache_set_json(
                cache_key,
                {
                    "reply": str(agent_result.get("reply", "")),
                    "sources": agent_result.get("sources", []),
                    "resources": agent_result.get("resources", []),
                },
            )

        reply = str(agent_result.get("reply", ""))
        sources_raw = agent_result.get("sources", [])
        sources = [str(item) for item in sources_raw] if isinstance(sources_raw, list) else []
        resources_raw = agent_result.get("resources", [])
        resources = [item for item in resources_raw if isinstance(item, dict)] if isinstance(resources_raw, list) else []

        await append_chat_exchange(
>>>>>>> origin/khaled
            db,
            user_id=user_id,
<<<<<<< HEAD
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
=======
            user_message=payload.message,
            ai_reply=reply,
            sources=sources,
            resources=resources,
        )

        # Auto-name the conversation from the first user question + first assistant answer
        current_title = await get_session_title(db, session_id) or ""
        if not current_title.strip() or current_title.strip().lower() == "summarize":
            new_title = _generate_title(payload.message, reply)
            await update_session_title(db, session_id, new_title)
            current_title = new_title

        await log_audit(db, user_id=user_id, session_id=session_id, outcome="success")
        await db.commit()

        return ChatResponse(reply=reply, sources=sources, resources=resources, session_title=current_title)
>>>>>>> origin/khaled
    except HTTPException:
        await db.rollback()
        raise
    except RuntimeError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to execute chat flow") from exc
