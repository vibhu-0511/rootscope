from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class LogStreamCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    container_name: str | None = None
    docker_host: str = "unix:///var/run/docker.sock"
    log_levels: list[str] = ["ERROR", "WARN"]
    keyword_filters: list[str] = []
    retention_hours: int = Field(default=168, ge=1, le=8760)  # 1h–1yr


class LogStreamUpdate(BaseModel):
    name: str | None = None
    container_name: str | None = None
    docker_host: str | None = None
    log_levels: list[str] | None = None
    keyword_filters: list[str] | None = None
    retention_hours: int | None = None
    is_active: bool | None = None


class LogStreamOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    container_name: str | None
    docker_host: str
    log_levels: list[Any]
    keyword_filters: list[Any]
    retention_hours: int
    is_active: bool
    last_ingested_at: datetime | None
    error_count: int
    created_at: datetime


class LogStreamTestResult(BaseModel):
    ok: bool
    message: str
    container_status: str | None = None
    recent_log_sample: str | None = None


class LogEntryOut(BaseModel):
    id: int
    log_stream_id: uuid.UUID
    timestamp: datetime
    level: str | None
    message: str
    error_type: str | None
    stack_trace: str | None
    created_at: datetime
