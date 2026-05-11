from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    sources: list[Any] = []
    created_at: datetime


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    title: str | None
    created_at: datetime
    updated_at: datetime
    # populated on detail fetch
    messages: list[MessageOut] = []


class ConversationCreate(BaseModel):
    title: str | None = None


class ConversationTitleUpdate(BaseModel):
    title: str


class MessageCreate(BaseModel):
    role: str = "user"
    content: str
    sources: list[Any] = []
