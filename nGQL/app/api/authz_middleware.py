from __future__ import annotations

from collections.abc import Callable

from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.security import parse_bearer_token, verify_access_token
from app.db.postgres import AsyncSessionLocal
from app.db.repository import has_permission


PROTECTED_PREFIXES = (
    "/api/v1/chat",
    "/api/v1/legislation",
)


async def authz_middleware(request: Request, call_next: Callable):
    path = request.url.path
    if not any(path.startswith(prefix) for prefix in PROTECTED_PREFIXES):
        return await call_next(request)

    token = parse_bearer_token(request.headers.get("authorization"))
    user = verify_access_token(token)
    if user is None:
        return JSONResponse(status_code=401, content={"detail": "Unauthorized"})

    request.state.auth_user_id = user.user_id
    request.state.auth_email = user.email

    if path.startswith("/api/v1/chat"):
        async with AsyncSessionLocal() as session:
            allowed = await has_permission(session, user.user_id, "chatbot.query")
            if not allowed:
                return JSONResponse(status_code=403, content={"detail": "Forbidden"})

    return await call_next(request)
