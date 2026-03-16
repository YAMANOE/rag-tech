from __future__ import annotations

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.schemas import Principal
from app.auth.service import get_current_user
from app.auth.tokens import decode_access_token
from app.db.postgres import get_db_session


bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db_session),
) -> Principal:
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing access token.")

    payload = decode_access_token(credentials.credentials)
    if payload is None or not payload.subject:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid access token.")

    user = await get_current_user(db, payload.subject)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User is unavailable.")
    return Principal(**user.model_dump())


def require_permissions(*required: str):
    async def dependency(principal: Principal = Depends(get_current_principal)) -> Principal:
        missing = [permission for permission in required if permission not in principal.permissions]
        if missing and "super_admin" not in principal.roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"missing_permissions": missing},
            )
        return principal

    return dependency
