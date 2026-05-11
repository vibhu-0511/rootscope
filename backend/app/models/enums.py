"""Enumerations used across the codebase. Stored as strings in the DB
(VARCHAR columns) so migrations don't depend on PostgreSQL enum types."""

from __future__ import annotations

from enum import StrEnum


class WorkspaceRole(StrEnum):
    OWNER = "OWNER"
    ADMIN = "ADMIN"
    MEMBER = "MEMBER"


class SourceType(StrEnum):
    JIRA = "jira"
    CONFLUENCE = "confluence"
    GITLAB = "gitlab"
    DOCKER_LOGS = "docker_logs"


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class SyncStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILURE = "failure"
