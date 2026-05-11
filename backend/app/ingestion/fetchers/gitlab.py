"""GitLab fetcher — issues + MRs + wiki pages via REST API v4."""

from __future__ import annotations

import re
from datetime import datetime

import httpx
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential

from app.ingestion.fetchers.base import BaseFetcher, RawDocument

log = structlog.get_logger(__name__)


def _headers(credentials: dict) -> dict[str, str]:
    token = credentials.get("token", "")
    return {"PRIVATE-TOKEN": token, "Accept": "application/json"}


def _md_to_text(md: str) -> str:
    """Minimal markdown → plain text (strip fences, headers, links)."""
    md = re.sub(r"```[\s\S]*?```", "", md or "")
    md = re.sub(r"!\[.*?\]\(.*?\)", "", md)
    md = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", md)
    md = re.sub(r"^#{1,6}\s+", "", md, flags=re.MULTILINE)
    return re.sub(r"\s+", " ", md).strip()


class GitLabFetcher(BaseFetcher):
    async def test_connection(self, config: dict, credentials: dict) -> tuple[bool, str]:
        base = config.get("base_url", "https://gitlab.com").rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get(f"{base}/api/v4/user", headers=_headers(credentials))
            if r.status_code == 200:
                name = r.json().get("name", "unknown")
                return True, f"Connected as {name}"
            return False, f"HTTP {r.status_code}"
        except Exception as exc:
            return False, str(exc)

    async def fetch_all(self, config: dict, credentials: dict) -> list[RawDocument]:
        base = config.get("base_url", "https://gitlab.com").rstrip("/")
        project_id = config["project_id"]
        hdrs = _headers(credentials)
        docs: list[RawDocument] = []

        async with httpx.AsyncClient(timeout=30) as client:
            docs += await self._fetch_issues(client, base, project_id, hdrs)
            docs += await self._fetch_mrs(client, base, project_id, hdrs)
            docs += await self._fetch_wikis(client, base, project_id, hdrs)

        log.info("gitlab.fetch_complete", project=project_id, count=len(docs))
        return docs

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
    async def _fetch_issues(
        self,
        client: httpx.AsyncClient,
        base: str,
        project_id: str,
        hdrs: dict,
    ) -> list[RawDocument]:
        docs: list[RawDocument] = []
        page = 1
        while True:
            r = await client.get(
                f"{base}/api/v4/projects/{project_id}/issues",
                headers=hdrs,
                params={"per_page": 100, "page": page, "order_by": "updated_at"},
            )
            r.raise_for_status()
            items = r.json()
            if not items:
                break
            for issue in items:
                body = _md_to_text(issue.get("description", "") or "")
                content = f"{issue.get('title', '')}\n\n{body}".strip()
                if not content:
                    continue
                updated = issue.get("updated_at", "")
                docs.append(RawDocument(
                    source_id=f"issue-{issue['iid']}",
                    title=f"[Issue #{issue['iid']}] {issue.get('title', '')}",
                    content=content,
                    source_type="gitlab",
                    source_url=issue.get("web_url"),
                    metadata={
                        "type": "issue",
                        "state": issue.get("state", ""),
                        "labels": issue.get("labels", []),
                    },
                    source_updated_at=datetime.fromisoformat(updated.replace("Z", "+00:00")) if updated else None,
                ))
            if len(items) < 100:
                break
            page += 1
        return docs

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
    async def _fetch_mrs(
        self,
        client: httpx.AsyncClient,
        base: str,
        project_id: str,
        hdrs: dict,
    ) -> list[RawDocument]:
        docs: list[RawDocument] = []
        page = 1
        while True:
            r = await client.get(
                f"{base}/api/v4/projects/{project_id}/merge_requests",
                headers=hdrs,
                params={"per_page": 100, "page": page, "order_by": "updated_at"},
            )
            r.raise_for_status()
            items = r.json()
            if not items:
                break
            for mr in items:
                body = _md_to_text(mr.get("description", "") or "")
                content = f"{mr.get('title', '')}\n\n{body}".strip()
                if not content:
                    continue
                updated = mr.get("updated_at", "")
                docs.append(RawDocument(
                    source_id=f"mr-{mr['iid']}",
                    title=f"[MR !{mr['iid']}] {mr.get('title', '')}",
                    content=content,
                    source_type="gitlab",
                    source_url=mr.get("web_url"),
                    metadata={
                        "type": "merge_request",
                        "state": mr.get("state", ""),
                        "target_branch": mr.get("target_branch", ""),
                    },
                    source_updated_at=datetime.fromisoformat(updated.replace("Z", "+00:00")) if updated else None,
                ))
            if len(items) < 100:
                break
            page += 1
        return docs

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
    async def _fetch_wikis(
        self,
        client: httpx.AsyncClient,
        base: str,
        project_id: str,
        hdrs: dict,
    ) -> list[RawDocument]:
        r = await client.get(
            f"{base}/api/v4/projects/{project_id}/wikis",
            headers=hdrs,
            params={"with_content": 1},
        )
        if r.status_code == 404:
            return []
        r.raise_for_status()
        docs: list[RawDocument] = []
        for wiki in r.json():
            content = _md_to_text(wiki.get("content", "") or "")
            if not content:
                continue
            docs.append(RawDocument(
                source_id=f"wiki-{wiki.get('slug', '')}",
                title=wiki.get("title", "Wiki page"),
                content=content,
                source_type="gitlab",
                source_url=f"{base}/{project_id}/-/wikis/{wiki.get('slug', '')}",
                metadata={"type": "wiki", "slug": wiki.get("slug", "")},
            ))
        return docs
