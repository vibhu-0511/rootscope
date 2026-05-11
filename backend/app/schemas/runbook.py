from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RunbookParameter(BaseModel):
    name: str
    description: str = ""
    default: str = ""
    required: bool = False


class RunbookCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    query_template: str = Field(min_length=1)
    parameters: list[RunbookParameter] = []
    investigation_steps: list[str] = []
    tags: list[str] = []
    is_public: bool = True


class RunbookUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    query_template: str | None = None
    parameters: list[RunbookParameter] | None = None
    investigation_steps: list[str] | None = None
    tags: list[str] | None = None
    is_public: bool | None = None


class RunbookOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    created_by: uuid.UUID
    name: str
    description: str | None
    query_template: str
    parameters: list[Any]
    investigation_steps: list[Any]
    tags: list[Any]
    is_public: bool
    run_count: int
    success_count: int
    avg_helpful_rating: float | None
    created_at: datetime
    updated_at: datetime


class RunbookFromQueryCreate(BaseModel):
    """Save an existing query as a new runbook."""
    name: str = Field(min_length=1, max_length=255)
    query: str
    description: str | None = None
    tags: list[str] = []


class RunbookExecuteRequest(BaseModel):
    parameters: dict[str, str] = {}


class RunbookExecuteOut(BaseModel):
    execution_id: uuid.UUID
    runbook_id: uuid.UUID
    resolved_query: str
    # Populated after agent run
    answer: str | None = None
    citations: list[Any] = []
