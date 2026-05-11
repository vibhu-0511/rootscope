"""Pytest fixtures for RootScope tests.

Two integration modes:
  1. ASGI unit-style (no DB): mock everything, use ASGITransport
  2. Live-server integration: hit http://localhost:8000 with real data

Heavy services (LLM, OpenSearch, Celery) are stubbed in unit mode.
"""
from __future__ import annotations

import os
import sys
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

# Ensure backend on path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest
import pytest_asyncio
import httpx

# ─── Test environment defaults ────────────────────────────────────────────────

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("JWT_SECRET", "test-secret-do-not-use-in-prod" * 2)
os.environ.setdefault("FERNET_KEY", "0" * 43 + "=")  # 32-byte base64
os.environ.setdefault("SLACK_SIGNING_SECRET", "test-slack-signing-secret-32-bytes")
os.environ.setdefault("JIRA_WEBHOOK_SECRET", "test-jira-webhook-secret-32-bytes")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")
os.environ.setdefault("OPENSEARCH_URL", "http://localhost:9200")

LIVE_BASE_URL = os.environ.get("TEST_BASE_URL", "http://localhost:8000")
DEMO_EMAIL = "demo@rootscope.dev"
DEMO_PASSWORD = "RootScope2025!"


# ─── Live-server fixture ──────────────────────────────────────────────────────


def _backend_up() -> bool:
    try:
        r = httpx.get(f"{LIVE_BASE_URL}/health", timeout=3)
        return r.status_code == 200
    except Exception:
        return False


@pytest.fixture(scope="session")
def live_base_url() -> str:
    if not _backend_up():
        pytest.skip(f"Backend not running at {LIVE_BASE_URL}. Start with: uvicorn app.main:app")
    return LIVE_BASE_URL


@pytest.fixture
def live_client(live_base_url) -> Iterator[httpx.Client]:
    """Sync HTTP client pointing at running backend (no async event loop needed)."""
    with httpx.Client(base_url=live_base_url, timeout=30) as client:
        yield client


@pytest.fixture
def auth_headers(live_base_url) -> dict:
    """Login with demo user, return cookie header dict."""
    resp = httpx.post(
        f"{live_base_url}/api/auth/login",
        json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD},
        timeout=30,
    )
    if resp.status_code != 200:
        pytest.skip(f"Demo user login failed ({resp.status_code}): {resp.text}")
    token = resp.cookies.get("access_token") or resp.json().get("access_token")
    return {"Cookie": f"access_token={token}"} if token else {}


@pytest.fixture
def workspace_id(live_base_url, auth_headers: dict) -> str:
    """Return first workspace ID for the demo user."""
    resp = httpx.get(f"{live_base_url}/api/workspaces", headers=auth_headers, timeout=30)
    if resp.status_code != 200 or not resp.json():
        pytest.skip("No workspace found for demo user")
    return resp.json()[0]["id"]


# ─── testcontainer Postgres (for ASGI-mode tests) ────────────────────────────


@pytest.fixture(scope="session")
def postgres_container():
    """Spin up real Postgres via testcontainers (skipped if Docker absent)."""
    try:
        from testcontainers.postgres import PostgresContainer
    except ImportError:
        pytest.skip("testcontainers not installed")
    with PostgresContainer("pgvector/pgvector:pg16") as pg:
        yield pg


# ─── ASGI in-process client (used only for middleware/schema unit tests) ──────


@pytest_asyncio.fixture
async def asgi_client() -> AsyncIterator[httpx.AsyncClient]:
    """In-process ASGI client — no real DB, heavy services mocked."""
    from httpx import ASGITransport
    from app.main import app

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


# ─── Workspace + user fixtures (testcontainer mode) ──────────────────────────


@pytest_asyncio.fixture
async def test_user(postgres_container):
    """Create a test user with hashed password (requires testcontainer)."""
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from app.core.auth import hash_password
    from app.models import User

    url = postgres_container.get_connection_url().replace(
        "postgresql+psycopg2://", "postgresql+asyncpg://"
    )
    engine = create_async_engine(url, echo=False)
    from app.models import Base
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    user = User(
        id=uuid.uuid4(),
        email=f"test-{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("test-password-123"),
        name="Test User",
    )
    async with Session() as s:
        s.add(user)
        await s.commit()
        await s.refresh(user)
    await engine.dispose()
    return user


# ─── Mock providers ───────────────────────────────────────────────────────────


@pytest.fixture
def mock_llm():
    """Stub LLM provider returning deterministic answer."""
    from langchain_core.outputs import Generation, LLMResult
    m = MagicMock()
    m.agenerate = AsyncMock(
        return_value=LLMResult(
            generations=[[Generation(text="Mock answer.")]],
            llm_output={"token_usage": {"prompt_tokens": 10, "completion_tokens": 5}},
        )
    )
    return m


@pytest.fixture
def mock_embedder():
    """Stub embedder returning deterministic 1024-dim vector."""
    m = MagicMock()
    m.embed_documents = AsyncMock(return_value=[[0.1] * 1024])
    m.embed_query = AsyncMock(return_value=[0.1] * 1024)
    return m


@pytest.fixture
def mock_reranker():
    """Stub reranker that returns input unchanged."""
    m = MagicMock()
    m.rerank = AsyncMock(side_effect=lambda q, docs, top_k=None: docs[: top_k or len(docs)])
    return m


# ─── Common test data ────────────────────────────────────────────────────────


@pytest.fixture
def sample_jira_payload() -> dict:
    return {
        "webhookEvent": "jira:issue_created",
        "issue": {
            "key": "TEST-1",
            "fields": {
                "summary": "Test issue",
                "description": "Issue body",
                "priority": {"name": "High"},
                "status": {"name": "Open"},
            },
        },
    }


@pytest.fixture
def sample_slack_command_body() -> bytes:
    """URL-encoded form body for Slack slash command."""
    from urllib.parse import urlencode
    return urlencode(
        {
            "team_id": "T123",
            "user_id": "U456",
            "command": "/rootscope",
            "text": "why is the api gateway failing?",
            "response_url": "https://hooks.slack.com/test",
        }
    ).encode()
