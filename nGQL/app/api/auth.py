from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_principal
from app.auth.schemas import (
    CurrentUser,
    LoginRequest,
    LoginResponse,
    MessageResponse,
    Principal,
    RefreshResponse,
    RegisterRequest,
)
from app.auth.service import (
    authenticate_user,
    get_current_user,
    hash_password,
    issue_session_tokens,
    revoke_refresh_token,
    rotate_refresh_token,
    update_last_login,
)
from app.auth.tokens import clear_refresh_cookie, set_refresh_cookie
from app.core.config import settings
from app.db.postgres import get_db_session
from app.db.repository import create_user_with_role, log_audit

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
) -> LoginResponse:
    user = await authenticate_user(db, payload.email.strip().lower(), payload.password)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    await update_last_login(db, user.userId)
    access_token, refresh_token, expires_in = await issue_session_tokens(db, user)
    await log_audit(
        db,
        user_id=user.userId,
        action_code="auth.login",
        entity_type="user",
        entity_id=user.userId,
        outcome="success",
        details={"email": user.email},
    )
    await db.commit()
    set_refresh_cookie(response, refresh_token)
    return LoginResponse(accessToken=access_token, expiresIn=expires_in, user=user)


@router.post("/register", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db_session),
) -> MessageResponse:
    normalized_email = payload.email.strip().lower()
    existing = await db.execute(
        text("SELECT 1 FROM authz.users WHERE email = :email LIMIT 1"),
        {"email": normalized_email},
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This email is already registered.")

    user_id = await create_user_with_role(
        db,
        email=normalized_email,
        password_hash=hash_password(payload.password),
        full_name=payload.fullName.strip(),
        role_code="viewer",
        actor_user_id=None,
    )
    await log_audit(
        db,
        user_id=user_id,
        action_code="auth.register",
        entity_type="user",
        entity_id=user_id,
        outcome="success",
        details={"email": normalized_email},
    )
    await db.commit()
    return MessageResponse(message="Account created successfully.")


@router.post("/refresh", response_model=RefreshResponse)
async def refresh(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
) -> RefreshResponse:
    cookie_token = request.cookies.get(settings.auth_refresh_cookie_name) or request.cookies.get("jpip_rt")
    if not cookie_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token is required.")

    user, access_token, refresh_token, expires_in = await rotate_refresh_token(db, cookie_token)
    await db.commit()
    set_refresh_cookie(response, refresh_token)
    return RefreshResponse(accessToken=access_token, expiresIn=expires_in, user=user)


@router.post("/logout", response_model=MessageResponse)
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
) -> MessageResponse:
    cookie_token = request.cookies.get(settings.auth_refresh_cookie_name) or request.cookies.get("jpip_rt")
    await revoke_refresh_token(db, cookie_token)
    await db.commit()
    clear_refresh_cookie(response)
    return MessageResponse(message="Logged out.")


@router.get("/me")
async def me(principal: Principal = Depends(get_current_principal)) -> dict[str, Any]:
    data = principal.model_dump()
    data["id"] = data["userId"]
    return {"user": data}
