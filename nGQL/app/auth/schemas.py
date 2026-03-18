from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field


RoleCode = Literal["super_admin", "admin", "viewer"]
PermissionCode = Literal[
    "regulation.read",
    "regulation.upload",
    "assistant.query",
    "audit.read",
    "conflict.read",
    "user.read",
    "user.write",
]


@dataclass(slots=True)
class AccessTokenPayload:
    subject: str
    email: str
    token_type: str
    expires_at: int
    issued_at: int
    token_id: str


class CurrentUser(BaseModel):
    userId: str
    id: str | None = None
    email: str
    fullName: str
    roles: list[RoleCode]
    permissions: list[str]
    preferredLang: Literal["ar", "en"] = "ar"


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=512)


class RegisterRequest(BaseModel):
    fullName: str = Field(..., min_length=1, max_length=255)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=512)


class LoginResponse(BaseModel):
    accessToken: str
    expiresIn: int
    user: CurrentUser


class RefreshResponse(LoginResponse):
    pass


class MessageResponse(BaseModel):
    message: str


class Principal(CurrentUser):
    pass
