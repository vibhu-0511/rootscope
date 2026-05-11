"""Jira fetcher — issues via REST API v3 with pagination + tenacity backoff."""

from __future__ import annotations

import base64
import html
import re
from datetime import datetime

import httpx
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential

from app.ingestion.fetchers.base import BaseFetcher, RawDocument

log = structlog.get_logger(__name__)

_JIRA_DATE_FMT = "%Y-%m-%dT%H:%M:%S.%f%z"


def _jira_headers(credentials: dict) -> dict[str, str]:
    username = credentials.get("username", "")
    token = credentials.get("token", "")
    if username:
        encoded = base64.b64encode(f"{username}:{token}".encode()).decode()
        return {"Authorization": f"Basic {encoded}", "Accept": "application/json"}
    return {"Authorization": f"Bearer {token}", "Accept": "application/json"}


def _strip_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return html.unescape(re.sub(r"\s+", " ", text)).strip()


def _adf_to_text(node: dict) -> str:
    """Minimal Atlassian Document Format → plain text converter."""
    if not isinstance(node, dict):
        return ""
    node_type = node.get("type", "")
    text = node.get("text", "")
    content = node.get("content", [])
    parts = [_adf_to_text(c) for c in content] if content else []
    if node_type == "hardBreak":
        return "\n"
    if node_type in ("paragraph", "heading", "bulletList", "orderedList"):
        return " ".join(parts) + "\n"
    return text + " ".join(parts)


class JiraFetcher(BaseFetcher):
    async def test_connection(self, config: dict, credentials: dict) -> tuple[bool, str]:
        url = config["base_url"].rstrip("/") + "/rest/api/3/myself"
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get(url, headers=_jira_headers(credentials))
            if r.status_code == 200:
                name = r.json().get("displayName", "unknown")
                return True, f"Connected as {name}"
            return False, f"HTTP {r.status_code}"
        except Exception as exc:
            return False, str(exc)

    async def fetch_all(self, config: dict, credentials: dict) -> list[RawDocument]:
        base_url = config["base_url"].rstrip("/")
        project_key = config["project_key"]
        headers = _jira_headers(credentials)
        docs: list[RawDocument] = []
        start = 0
        page_size = 100

        async with httpx.AsyncClient(timeout=30) as client:
            while True:
                issues = await self._fetch_page(
                    client, base_url, project_key, headers, start, page_size
                )
                if not issues:
                    break
                for issue in issues:
                    doc = self._issue_to_doc(issue, base_url)
                    if doc:
                        docs.append(doc)
                if len(issues) < page_size:
                    break
                start += page_size

        log.info("jira.fetch_complete", project=project_key, count=len(docs))
        return docs

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
    async def _fetch_page(
        self,
        client: httpx.AsyncClient,
        base_url: str,
        project_key: str,
        headers: dict,
        start: int,
        page_size: int,
    ) -> list[dict]:
        jql = f"project={project_key} ORDER BY updated DESC"
        params = {
            "jql": jql,
            "startAt": start,
            "maxResults": page_size,
            "fields": "summary,description,status,priority,assignee,updated,comment",
            "expand": "renderedFields",
        }
        r = await client.get(
            f"{base_url}/rest/api/3/search", headers=headers, params=params
        )
        r.raise_for_status()
        return r.json().get("issues", [])

    def _issue_to_doc(self, issue: dict, base_url: str) -> RawDocument | None:
        fields = issue.get("fields", {})
        key = issue.get("key", "")
        summary = fields.get("summary", "")

        # Extract description (ADF or plain)
        desc = fields.get("description") or {}
        if isinstance(desc, dict):
            body_text = _adf_to_text(desc)
        else:
            body_text = _strip_html(str(desc))

        # Include comments
        comments = fields.get("comment", {}).get("comments", [])
        comment_text = "\n".join(
            _adf_to_text(c.get("body", {})) if isinstance(c.get("body"), dict)
            else _strip_html(str(c.get("body", "")))
            for c in comments[:10]  # cap at 10 comments per issue
        )

        content = f"{summary}\n\n{body_text}\n\n{comment_text}".strip()
        if not content:
            return None

        updated_str = fields.get("updated", "")
        try:
            updated_at = datetime.strptime(updated_str, _JIRA_DATE_FMT) if updated_str else None
        except ValueError:
            updated_at = None

        return RawDocument(
            source_id=key,
            title=f"[{key}] {summary}",
            content=content,
            source_type="jira",
            source_url=f"{base_url}/browse/{key}",
            metadata={
                "status": fields.get("status", {}).get("name", ""),
                "priority": fields.get("priority", {}).get("name", ""),
                "assignee": (fields.get("assignee") or {}).get("displayName", ""),
                "project_key": key.split("-")[0] if "-" in key else key,
            },
            source_updated_at=updated_at,
        )
