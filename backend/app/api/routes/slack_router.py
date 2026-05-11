"""Slack slash-command + event handler (Phase 17).

Verification: HMAC-SHA256 of request body with SLACK_SIGNING_SECRET.
Slash command /rootscope <query> → async background task → response_url POST.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import time
from urllib.parse import parse_qs

import httpx
import structlog
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.postgres import get_db
from app.models import Workspace, WorkspaceMember, User

log = structlog.get_logger(__name__)
router = APIRouter()
_settings = get_settings()

_SLACK_MAX_AGE_SECONDS = 300  # 5 minutes replay window

# Re-export from core so existing imports don't break
from app.core.slack_utils import verify_slack_signature as _verify_slack_signature  # noqa: E402


# ─── Slack signature verification ─────────────────────────────────────────────


async def _require_slack_sig(
    request: Request,
    x_slack_request_timestamp: str = Header(None),
    x_slack_signature: str = Header(None),
) -> bytes:
    raw = await request.body()
    secret = getattr(_settings, "slack_signing_secret", None)
    if not secret:
        raise HTTPException(status_code=500, detail="SLACK_SIGNING_SECRET not configured")
    if not x_slack_request_timestamp or not x_slack_signature:
        raise HTTPException(status_code=400, detail="Missing Slack headers")
    if not _verify_slack_signature(raw, x_slack_request_timestamp, x_slack_signature, secret):
        raise HTTPException(status_code=401, detail="Invalid Slack signature")
    return raw


# ─── Slash command endpoint ────────────────────────────────────────────────────


@router.post("/command")
async def slack_slash_command(
    raw_body: bytes = Depends(_require_slack_sig),
    db: AsyncSession = Depends(get_db),
):
    """
    Handle /rootscope <query> slash command.
    Responds immediately with 200 + ack, then posts answer to response_url.
    """
    params = {k: v[0] for k, v in parse_qs(raw_body.decode()).items()}
    text = params.get("text", "").strip()
    response_url = params.get("response_url", "")
    user_id = params.get("user_id", "")
    team_id = params.get("team_id", "")

    if not text:
        return {
            "response_type": "ephemeral",
            "text": "Usage: `/rootscope <your question>`",
        }

    # Find workspace mapped to this Slack team
    workspace = await _find_workspace_for_team(team_id, db)
    if not workspace:
        return {
            "response_type": "ephemeral",
            "text": "⚠️ No RootScope workspace linked to this Slack workspace. "
                    "Go to Settings → Integrations to connect.",
        }

    # Kick off async task; immediately ack to Slack (must respond in <3s)
    asyncio.create_task(
        _run_query_and_respond(
            query=text,
            workspace_id=str(workspace.id),
            response_url=response_url,
            slack_user_id=user_id,
        )
    )

    return {
        "response_type": "ephemeral",
        "text": f"⏳ Searching for *{text}*… I'll post the answer here shortly.",
    }


# ─── Event subscriptions endpoint ─────────────────────────────────────────────


@router.post("/events")
async def slack_events(
    request: Request,
    raw_body: bytes = Depends(_require_slack_sig),
):
    """Handle Slack Event API (url_verification + app_mention)."""
    import json
    payload = json.loads(raw_body)

    # URL verification challenge
    if payload.get("type") == "url_verification":
        return {"challenge": payload["challenge"]}

    event = payload.get("event", {})
    if event.get("type") == "app_mention":
        # Strip bot mention from text
        text = event.get("text", "")
        # Remove <@BOTID> prefix
        clean = " ".join(w for w in text.split() if not w.startswith("<@"))
        channel = event.get("channel", "")
        team_id = payload.get("team_id", "")

        asyncio.create_task(
            _run_query_and_post_to_channel(
                query=clean,
                team_id=team_id,
                channel=channel,
            )
        )

    return {"ok": True}


# ─── Async responders ─────────────────────────────────────────────────────────


async def _run_query_and_respond(
    query: str,
    workspace_id: str,
    response_url: str,
    slack_user_id: str,
) -> None:
    """Run agent query and POST result back to Slack response_url."""
    try:
        from app.db.postgres import SessionLocal
        from app.agent.graph import build_agent_graph as build_graph

        async with SessionLocal() as db:
            graph = await build_graph(workspace_id, db)
            result = await graph.ainvoke({"query": query})

        answer = result.get("answer", "No answer generated.")
        citations = result.get("citations", [])

        blocks = _format_slack_blocks(query, answer, citations)

        async with httpx.AsyncClient() as client:
            await client.post(
                response_url,
                json={
                    "response_type": "in_channel",
                    "blocks": blocks,
                },
                timeout=10,
            )
    except Exception as exc:
        log.error("slack.respond_failed", error=str(exc))
        async with httpx.AsyncClient() as client:
            await client.post(
                response_url,
                json={
                    "response_type": "ephemeral",
                    "text": f"❌ Error running query: {exc}",
                },
                timeout=10,
            )


async def _run_query_and_post_to_channel(
    query: str,
    team_id: str,
    channel: str,
) -> None:
    """For app_mention events — post answer directly to the channel."""
    bot_token = getattr(_settings, "slack_bot_token", None)
    if not bot_token or not query:
        return
    try:
        from app.db.postgres import SessionLocal
        from app.agent.graph import build_agent_graph as build_graph

        async with SessionLocal() as db:
            ws = await _find_workspace_for_team(team_id, db)
            if not ws:
                return
            graph = await build_graph(str(ws.id), db)
            result = await graph.ainvoke({"query": query})

        answer = result.get("answer", "No answer generated.")
        citations = result.get("citations", [])
        blocks = _format_slack_blocks(query, answer, citations)

        async with httpx.AsyncClient() as client:
            await client.post(
                "https://slack.com/api/chat.postMessage",
                headers={"Authorization": f"Bearer {bot_token}"},
                json={"channel": channel, "blocks": blocks},
                timeout=10,
            )
    except Exception as exc:
        log.error("slack.mention_failed", error=str(exc))


# ─── Helpers ──────────────────────────────────────────────────────────────────


async def _find_workspace_for_team(
    team_id: str, db: AsyncSession
) -> Workspace | None:
    """Look up workspace by slack_team_id stored in workspace metadata."""
    result = await db.execute(
        select(Workspace).where(
            Workspace.metadata_["slack_team_id"].as_string() == team_id
        )
    )
    return result.scalar_one_or_none()


def _format_slack_blocks(query: str, answer: str, citations: list) -> list:
    """Build Slack Block Kit payload."""
    blocks: list = [
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*Q: {query}*\n\n{answer}",
            },
        }
    ]
    if citations:
        refs = "\n".join(
            f"• <{c.get('url', '#')}|{c.get('title', 'Source')}>"
            if c.get("url")
            else f"• {c.get('title', 'Source')}"
            for c in citations[:5]
        )
        blocks.append({"type": "divider"})
        blocks.append(
            {
                "type": "context",
                "elements": [{"type": "mrkdwn", "text": f"*Sources:*\n{refs}"}],
            }
        )
    return blocks
