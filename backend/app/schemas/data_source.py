from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SourceType = Literal["jira", "confluence", "gitlab"]


class DataSourceCreate(BaseModel):
    source_type: SourceType
    name: str = Field(min_length=1, max_length=100)
    # source-specific config (base_url, project_key, space_key, project_id …)
    config: dict[str, Any]
    # plaintext credentials — Fernet-encrypted before DB write, never returned
    credentials: dict[str, str]


class DataSourceUpdate(BaseModel):
    name: str | None = None
    config: dict[str, Any] | None = None
    credentials: dict[str, str] | None = None
    is_active: bool | None = None


class DataSourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    source_type: str
    name: str
    config: dict[str, Any]
    webhook_url: str | None = None
    is_active: bool
    last_sync_at: datetime | None
    last_sync_status: str | None
    error_message: str | None
    created_at: datetime


class TestConnectionResult(BaseModel):
    ok: bool
    message: str


class SyncStatusOut(BaseModel):
    data_source_id: uuid.UUID
    status: str  # idle | running | success | failed
    documents_synced: int = 0
    last_sync_at: datetime | None = None
    error_message: str | None = None
