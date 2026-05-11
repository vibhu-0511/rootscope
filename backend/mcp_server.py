"""RootScope MCP Server (Phase 20).

Exposes search and agent-query tools via the Model Context Protocol so
any MCP-compatible host (Claude Desktop, Cursor, Copilot) can query
RootScope directly.

Usage:
    python -m mcp_server                       # stdio (default)
    python -m mcp_server --transport sse       # SSE on :8001

Requires: pip install mcp fastapi uvicorn
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys

import structlog

log = structlog.get_logger(__name__)


# ─── Tool definitions ─────────────────────────────────────────────────────────

TOOLS = [
    {
        "name": "rootscope_search",
        "description": (
            "Hybrid semantic + keyword search across Jira, Confluence, GitLab, and Docker logs "
            "indexed in this RootScope workspace. Returns ranked document excerpts with source URLs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Natural-language search query.",
                },
                "top_k": {
                    "type": "integer",
                    "description": "Number of results to return (default 5, max 20).",
                    "default": 5,
                },
                "source_type": {
                    "type": "string",
                    "description": "Filter by source: jira | confluence | gitlab | docker_logs",
                    "enum": ["jira", "confluence", "gitlab", "docker_logs"],
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "rootscope_ask",
        "description": (
            "Ask RootScope's AI agent a question. The agent rewrites the query, retrieves "
            "relevant documents, generates a grounded answer, and returns citations."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": "The engineering question to answer.",
                },
                "conversation_id": {
                    "type": "string",
                    "description": "Optional conversation ID for multi-turn context.",
                },
            },
            "required": ["question"],
        },
    },
    {
        "name": "rootscope_timeline",
        "description": (
            "Build an incident timeline by aggregating events from Jira, GitLab commits, "
            "Confluence pages, and Docker logs around a time window."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "incident_id": {
                    "type": "string",
                    "description": "Jira issue key or free-text incident description.",
                },
                "hours_window": {
                    "type": "integer",
                    "description": "Hours before/after incident to include (default 24).",
                    "default": 24,
                },
            },
            "required": ["incident_id"],
        },
    },
]


# ─── Tool handlers ────────────────────────────────────────────────────────────

async def handle_search(args: dict) -> list[dict]:
    """Call the RootScope search API and return formatted results."""
    import httpx

    api_base = os.getenv("ROOTSCOPE_API_URL", "http://localhost:8000")
    workspace_id = os.getenv("ROOTSCOPE_WORKSPACE_ID", "")
    api_key = os.getenv("ROOTSCOPE_API_KEY", "")

    params = {"q": args["query"], "top_k": args.get("top_k", 5)}
    if args.get("source_type"):
        params["source_type"] = args["source_type"]

    headers = {"X-Workspace-Id": workspace_id}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    async with httpx.AsyncClient() as client:
        r = await client.get(f"{api_base}/api/search", params=params, headers=headers, timeout=20)
        r.raise_for_status()
        hits = r.json()

    results = []
    for h in hits[:args.get("top_k", 5)]:
        results.append(
            {
                "type": "text",
                "text": (
                    f"**{h.get('title', 'Untitled')}** ({h.get('source_type', '')})\n"
                    f"{h.get('excerpt', '')}\n"
                    f"Source: {h.get('source_url') or 'N/A'}\n"
                    f"Score: {h.get('score', 0):.3f}"
                ),
            }
        )
    return results or [{"type": "text", "text": "No results found."}]


async def handle_ask(args: dict) -> list[dict]:
    """Call the RootScope agent query endpoint."""
    import httpx

    api_base = os.getenv("ROOTSCOPE_API_URL", "http://localhost:8000")
    workspace_id = os.getenv("ROOTSCOPE_WORKSPACE_ID", "")
    api_key = os.getenv("ROOTSCOPE_API_KEY", "")

    headers = {"X-Workspace-Id": workspace_id, "Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {"query": args["question"]}
    if args.get("conversation_id"):
        payload["conversation_id"] = args["conversation_id"]

    async with httpx.AsyncClient() as client:
        r = await client.post(
            f"{api_base}/api/query", json=payload, headers=headers, timeout=60
        )
        r.raise_for_status()
        data = r.json()

    answer = data.get("answer", "No answer generated.")
    citations = data.get("citations", [])

    text = answer
    if citations:
        text += "\n\n**Sources:**\n"
        for c in citations[:5]:
            title = c.get("title", "Source")
            url = c.get("source_url") or c.get("url", "")
            text += f"- [{title}]({url})\n" if url else f"- {title}\n"

    return [{"type": "text", "text": text}]


async def handle_timeline(args: dict) -> list[dict]:
    """Fetch an incident timeline via the RootScope agent."""
    query = f"Build incident timeline for {args['incident_id']}"
    return await handle_ask({"question": query})


HANDLERS = {
    "rootscope_search": handle_search,
    "rootscope_ask": handle_ask,
    "rootscope_timeline": handle_timeline,
}


# ─── MCP stdio transport ──────────────────────────────────────────────────────

class StdioServer:
    """Minimal MCP stdio server (JSON-RPC 2.0 over stdin/stdout)."""

    async def run(self) -> None:
        import json

        reader = asyncio.StreamReader()
        protocol = asyncio.StreamReaderProtocol(reader)
        loop = asyncio.get_event_loop()
        await loop.connect_read_pipe(lambda: protocol, sys.stdin.buffer)
        writer_transport, writer_protocol = await loop.connect_write_pipe(
            asyncio.BaseProtocol, sys.stdout.buffer
        )
        writer = asyncio.StreamWriter(writer_transport, writer_protocol, None, loop)

        log.info("mcp_server.stdio_ready")

        while True:
            try:
                line = await reader.readline()
                if not line:
                    break
                request = json.loads(line.decode())
                response = await self._handle(request)
                writer.write((json.dumps(response) + "\n").encode())
                await writer.drain()
            except Exception as exc:
                log.error("mcp_server.error", error=str(exc))

    async def _handle(self, req: dict) -> dict:
        method = req.get("method", "")
        req_id = req.get("id")

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "rootscope", "version": "2.0.0"},
                },
            }

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

        if method == "tools/call":
            params = req.get("params", {})
            tool_name = params.get("name")
            tool_args = params.get("arguments", {})
            handler = HANDLERS.get(tool_name)
            if not handler:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"},
                }
            try:
                content = await handler(tool_args)
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"content": content, "isError": False},
                }
            except Exception as exc:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": f"Error: {exc}"}],
                        "isError": True,
                    },
                }

        # notifications / unknown — no response needed
        return {"jsonrpc": "2.0", "id": req_id, "result": None}


# ─── SSE transport (optional) ─────────────────────────────────────────────────

def run_sse_server(host: str = "0.0.0.0", port: int = 8001) -> None:
    """FastAPI-based SSE transport for MCP."""
    import json
    import uvicorn
    from fastapi import FastAPI, Request
    from fastapi.responses import StreamingResponse
    from starlette.responses import JSONResponse

    app = FastAPI(title="RootScope MCP (SSE)")

    @app.get("/")
    async def info():
        return {"server": "rootscope-mcp", "version": "2.0.0", "transport": "sse"}

    @app.post("/message")
    async def message(request: Request):
        req = await request.json()
        server = StdioServer()
        result = await server._handle(req)
        return JSONResponse(result)

    uvicorn.run(app, host=host, port=port)


# ─── Entry point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="RootScope MCP Server")
    parser.add_argument("--transport", choices=["stdio", "sse"], default="stdio")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()

    if args.transport == "sse":
        run_sse_server(args.host, args.port)
    else:
        asyncio.run(StdioServer().run())
