from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")


class WorkspaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    owner_email: EmailStr
    created_at: datetime
    role: str | None = None  # caller's role within this workspace, when applicable


class WorkspaceMemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    email: EmailStr
    name: str | None
    role: str
    created_at: datetime


class WorkspaceMemberInvite(BaseModel):
    email: EmailStr
    role: str = Field(default="MEMBER", pattern=r"^(OWNER|ADMIN|MEMBER)$")


class ProviderSettingsUpdate(BaseModel):
    llm_provider: str | None = None
    embedding_provider: str | None = None
    reranker_provider: str | None = None
