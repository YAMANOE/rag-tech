from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_permissions
from app.auth.schemas import Principal
from app.auth.service import hash_password
from app.db.postgres import get_db_session
from app.db.repository import (
    create_user_with_role,
    list_admin_users,
    log_audit,
    soft_delete_user,
    update_user_role,
)

router = APIRouter(prefix="/api/v1/admin", tags=["admin-users"])


class CreateUserRequest(BaseModel):
    fullName: str = Field(..., min_length=1, max_length=255)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=512)
    role: str = Field(default="viewer")


class UpdateUserRequest(BaseModel):
    role: str = Field(..., min_length=3, max_length=32)


@router.get("/users")
async def get_users(
    _: Principal = Depends(require_permissions("user.read")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, list[dict]]:
    return {"users": await list_admin_users(db)}


@router.post("/users", status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: CreateUserRequest,
    principal: Principal = Depends(require_permissions("user.write")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, bool]:
    role_code = payload.role if payload.role in {"admin", "viewer"} else "viewer"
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
        role_code=role_code,
        actor_user_id=principal.userId,
    )
    await log_audit(
        db,
        user_id=principal.userId,
        action_code="user.create",
        entity_type="user",
        entity_id=user_id,
        entity_label=payload.fullName.strip(),
        outcome="success",
        details={"email": normalized_email, "role": role_code},
    )
    await db.commit()
    return {"success": True}


@router.patch("/users/{user_id}")
async def update_user(
    user_id: str,
    payload: UpdateUserRequest,
    principal: Principal = Depends(require_permissions("user.write")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, bool]:
    role_code = payload.role if payload.role in {"viewer", "admin", "super_admin"} else "viewer"
    updated = await update_user_role(
        db,
        target_user_id=user_id,
        role_code=role_code,
        actor_user_id=principal.userId,
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    await log_audit(
        db,
        user_id=principal.userId,
        action_code="user.role.update",
        entity_type="user",
        entity_id=user_id,
        outcome="success",
        details={"role": role_code},
    )
    await db.commit()
    return {"success": True}


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: str,
    principal: Principal = Depends(require_permissions("user.write")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, bool]:
    if user_id == principal.userId:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot delete your own account.")
    deleted = await soft_delete_user(db, target_user_id=user_id, actor_user_id=principal.userId)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    await log_audit(
        db,
        user_id=principal.userId,
        action_code="user.delete",
        entity_type="user",
        entity_id=user_id,
        outcome="success",
    )
    await db.commit()
    return {"success": True}
