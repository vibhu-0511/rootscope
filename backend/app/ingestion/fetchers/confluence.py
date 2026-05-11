"""Confluence fetcher — pages + blog posts via REST API v1."""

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


def _headers(credentials: dict) -> dict[str, str]:
    username = credentials.get("username", "")
    token = credentials.get("token", "")
    if username:
        encoded = base64.b64encode(f"{username}:{token}".encode()).decode()
        return {"Authorization": f"Basic {encoded}", "Accept": "application/json"}
    return {"Authorization": f"Bearer {token}", "Accept": "application/json"}


def _strip_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return html.unescape(re.sub(r"\s+", " ", text)).strip()


class ConfluenceFetcher(BaseFetcher):
    async def test_connection(self, config: dict, credentials: dict) -> tuple[bool, str]:
        base = config["base_url"].rstrip("/")
        url = f"{base}/wiki/rest/api/user/current"
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get(url, headers=_headers(credentials))
            if r.status_code == 200:
                name = r.json().get("displayName", "unknown")
                return True, f"Connected as {name}"
            return False, f"HTTP {r.status_code}"
        except Exception as exc:
            return False, str(exc)

    async def fetch_all(self, config: dict, credentials: dict) -> list[RawDocument]:
        base = config["base_url"].rstrip("/")
        space_key = config["space_key"]
        hdrs = _headers(credentials)
        docs: list[RawDocument] = []
        start = 0
        limit = 50

        async with httpx.AsyncClient(timeout=30) as client:
            while True:
                pages = await self._fetch_page(client, base, space_key, hdrs, start, limit)
                if not pages:
                    break
                for page in pages:
                    doc = self._page_to_doc(page, base)
                    if doc:
                        docs.append(doc)
                if len(pages) < limit:
                    break
                start += limit

        log.info("confluence.fetch_complete", space=space_key, count=len(docs))
        return docs

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
    async def _fetch_page(
        self,
        client: httpx.AsyncClient,
        base: str,
        space_key: str,
        hdrs: dict,
        start: int,
        limit: int,
    ) -> list[dict]:
        params = {
            "spaceKey": space_key,
            "expand": "body.storage,version,metadata.labels",
            "start": start,
            "limit": limit,
            "type": "page",
        }
        r = await client.get(f"{base}/wiki/rest/api/content", headers=hdrs, params=params)
        r.raise_for_status()
        return r.json().get("results", [])

    def _page_to_doc(self, page: dict, base: str) -> RawDocument | None:
        title = page.get("title", "")
        body_html = page.get("body", {}).get("storage", {}).get("value", "")
        content = _strip_html(body_html)
        if not content:
            return None

        page_id = page.get("id", "")
        updated_str = page.get("version", {}).get("when", "")
        try:
            updated_at = datetime.fromisoformat(updated_str.replace("Z", "+00:00")) if updated_str else None
        except ValueError:
            updated_at = None

        labels = [
            lbl.get("name", "")
            for lbl in page.get("metadata", {}).get("labels", {}).get("results", [])
        ]

        return RawDocument(
            source_id=page_id,
            title=title,
            content=content,
            source_type="confluence",
            source_url=f"{base}/wiki/spaces/{page.get('space', {}).get('key', '')}/pages/{page_id}",
            metadata={"labels": labels, "space_key": page.get("space", {}).get("key", "")},
            source_updated_at=updated_at,
        )
