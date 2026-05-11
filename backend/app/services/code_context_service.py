"""Phase 13 — Code context service.

Fetches source code from GitLab at a given file path + line, expands to the
enclosing function/class using tree-sitter, and caches the snippet in Redis.

Cache key  : rs:code:{workspace_id}:{sha256(file_path+line)}
Cache TTL  : 3600s (1 hour)
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import urllib.parse
from typing import Any

import httpx

from app.core.redis_client import get_redis

log = logging.getLogger(__name__)

CACHE_TTL = 3600
_CONTEXT_LINES = 40  # fallback window when tree-sitter unavailable


# ─── Redis helpers ────────────────────────────────────────────────────────────

def _cache_key(workspace_id: str, file_path: str, line: int | None) -> str:
    raw = f"{workspace_id}:{file_path}:{line}"
    h = hashlib.sha256(raw.encode()).hexdigest()[:24]
    return f"rs:code:{h}"


async def _get_cached(key: str) -> dict | None:
    try:
        redis = await get_redis()
        raw = await redis.get(key)
        if raw:
            return json.loads(raw)
    except Exception:
        pass
    return None


async def _set_cached(key: str, data: dict) -> None:
    try:
        redis = await get_redis()
        await redis.set(key, json.dumps(data), ex=CACHE_TTL)
    except Exception:
        pass


# ─── tree-sitter expansion ────────────────────────────────────────────────────

def _expand_with_treesitter(source: str, target_line: int, lang: str) -> tuple[int, int]:
    """Return (start_line, end_line) of enclosing function/class (1-based).

    Falls back to ±CONTEXT_LINES window on failure.
    """
    try:
        import tree_sitter_languages  # type: ignore[import-untyped]
        from tree_sitter import Language, Parser  # type: ignore[import-untyped]

        lang_obj = tree_sitter_languages.get_language(lang)
        parser = Parser()
        parser.set_language(lang_obj)
        tree = parser.parse(source.encode())

        fn_types = {
            "python": {"function_definition", "class_definition"},
            "javascript": {"function_declaration", "arrow_function", "method_definition", "class_declaration"},
            "typescript": {"function_declaration", "arrow_function", "method_definition", "class_declaration"},
            "go": {"function_declaration", "method_declaration"},
            "java": {"method_declaration", "class_declaration"},
            "rust": {"function_item", "impl_item"},
        }.get(lang, {"function_definition"})

        # Walk tree to find innermost enclosing function
        def _find(node: Any, best: Any = None) -> Any:
            start = node.start_point[0] + 1  # 1-based
            end = node.end_point[0] + 1
            if start <= target_line <= end:
                if node.type in fn_types:
                    best = node
                for child in node.children:
                    result = _find(child, best)
                    if result is not None:
                        best = result
            return best

        enclosing = _find(tree.root_node)
        if enclosing:
            return enclosing.start_point[0] + 1, enclosing.end_point[0] + 1

    except Exception as exc:
        log.debug("tree-sitter expansion failed: %s", exc)

    # Fallback: simple context window
    total = source.count("\n") + 1
    start = max(1, target_line - CONTEXT_LINES // 2)
    end = min(total, target_line + CONTEXT_LINES // 2)
    return start, end


def _detect_lang(path: str) -> str:
    ext = path.rsplit(".", 1)[-1].lower() if "." in path else ""
    return {
        "py": "python", "js": "javascript", "ts": "typescript",
        "go": "go", "java": "java", "rs": "rust", "rb": "ruby",
        "cpp": "cpp", "c": "c", "cs": "csharp",
    }.get(ext, "python")


# ─── GitLab API fetch ─────────────────────────────────────────────────────────

async def _fetch_from_gitlab(
    base_url: str,
    project_id: str,
    file_path: str,
    token: str,
    ref: str = "HEAD",
) -> str:
    """Return raw file content from GitLab Files API."""
    encoded = urllib.parse.quote(file_path, safe="")
    url = f"{base_url.rstrip('/')}/api/v4/projects/{urllib.parse.quote(project_id, safe='')}/repository/files/{encoded}/raw"
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(url, params={"ref": ref}, headers={"PRIVATE-TOKEN": token})
        r.raise_for_status()
        return r.text


# ─── Public API ──────────────────────────────────────────────────────────────

async def get_code_context(
    workspace_id: str,
    file_path: str,
    line_number: int | None = None,
    *,
    db: Any = None,
) -> dict:
    """Return code snippet dict with keys: file_path, language, start_line,
    end_line, snippet, source (gitlab | cache | fallback).
    """
    cache_key = _cache_key(workspace_id, file_path, line_number)
    cached = await _get_cached(cache_key)
    if cached:
        cached["source"] = "cache"
        return cached

    # Look up GitLab data source credentials
    source_content: str | None = None
    project_id: str | None = None

    if db is not None:
        try:
            from sqlalchemy import select
            from app.models.data_source import DataSource
            from app.core.security import decrypt_credentials

            row = await db.scalar(
                select(DataSource).where(
                    DataSource.workspace_id == workspace_id,
                    DataSource.source_type == "gitlab",
                    DataSource.is_active.is_(True),
                )
            )
            if row:
                creds = decrypt_credentials(row.credentials_encrypted)
                project_id = row.config.get("project_id") or row.config.get("project_path")
                token = creds.get("token", "")
                base_url = row.config.get("base_url", "https://gitlab.com")
                if project_id and token:
                    source_content = await _fetch_from_gitlab(
                        base_url, project_id, file_path, token
                    )
        except Exception as exc:
            log.warning("GitLab file fetch failed: %s", exc)

    if source_content is None:
        return {
            "file_path": file_path,
            "language": _detect_lang(file_path),
            "start_line": 1,
            "end_line": 0,
            "snippet": f"# Could not fetch {file_path} — no active GitLab data source or file not found.",
            "source": "fallback",
        }

    lang = _detect_lang(file_path)
    lines = source_content.splitlines()
    total = len(lines)

    if line_number:
        start, end = _expand_with_treesitter(source_content, line_number, lang)
    else:
        start, end = 1, min(total, 80)

    snippet_lines = lines[start - 1 : end]
    snippet = "\n".join(
        f"{start + i:>4} | {ln}" for i, ln in enumerate(snippet_lines)
    )

    result = {
        "file_path": file_path,
        "language": lang,
        "start_line": start,
        "end_line": end,
        "snippet": snippet,
        "source": "gitlab",
    }
    await _set_cached(cache_key, result)
    return result
