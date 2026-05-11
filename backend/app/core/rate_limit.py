"""slowapi rate limiter — per-workspace + per-IP key."""

from __future__ import annotations

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address


def _workspace_ip_key(request: Request) -> str:
    """Rate-limit key: workspace_id:ip (or just ip for unauthenticated requests)."""
    workspace_id = request.headers.get("x-workspace-id", "")
    ip = get_remote_address(request)
    return f"{workspace_id}:{ip}" if workspace_id else ip


limiter = Limiter(key_func=_workspace_ip_key, default_limits=["200/hour"])
