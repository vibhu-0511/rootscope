"""Abstract base fetcher + shared RawDocument dataclass."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class RawDocument:
    source_id: str          # unique ID within source (Jira issue key, GitLab MR IID, …)
    title: str
    content: str            # plain-text content (markdown stripped)
    source_type: str        # "jira" | "confluence" | "gitlab"
    source_url: str | None = None
    metadata: dict = field(default_factory=dict)
    source_updated_at: datetime | None = None


class BaseFetcher(ABC):
    """All fetchers implement this interface."""

    @abstractmethod
    async def fetch_all(self, config: dict, credentials: dict) -> list[RawDocument]:
        """Fetch every document from the data source.

        Args:
            config: source-specific settings (base_url, project_key, …)
            credentials: decrypted credentials (token, username, …)
        """

    @abstractmethod
    async def test_connection(self, config: dict, credentials: dict) -> tuple[bool, str]:
        """Ping the API to verify credentials.

        Returns:
            (True, "Connected as …") on success, (False, "<error>") on failure.
        """
