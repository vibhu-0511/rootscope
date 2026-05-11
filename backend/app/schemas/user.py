from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str | None = Field(default=None, max_length=255)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    name: str | None
    created_at: datetime


class AuthResponse(BaseModel):
    """Returned by login/signup.  Access token is set as httpOnly cookie — not in body."""

    user: UserOut


# Legacy alias kept so any existing imports don't immediately break.
# Remove once all callers are updated.
class TokenResponse(AuthResponse):
    pass
