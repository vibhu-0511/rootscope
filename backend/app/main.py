from __future__ import annotations

import faulthandler
import os

faulthandler.enable()  # Print C-level stack trace on crash (SEG fault / access violation)

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

try:
    import torch
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
except ImportError:
    pass

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.api.routes import (
    analytics_router,
    auth_router,
    cluster_router,
    conversation_router,
    data_source_router,
    feedback_router,
    health_router,
    invitation_router,
    log_stream_router,
    query_router,
    runbook_router,
    search_router,
    slack_router,
    stream_router,
    traces_router,
    webhook_router,
    workspace_router,
)
from app.core.cache import ensure_cache_index
from app.core.logging import configure_logging
from app.core.rate_limit import limiter
from app.core.redis_client import close_redis
from app.core.telemetry import configure_telemetry
from app.db.opensearch import close_opensearch

configure_logging()
log = structlog.get_logger(__name__)


def _preimport_ml_libs() -> None:
    """Import pyarrow/pandas/sklearn/sentence_transformers in the main thread.

    On Windows, pyarrow's DLL initialization uses IOCP primitives that conflict
    with asyncio's ProactorEventLoop when imported from a ThreadPoolExecutor thread.
    Pre-importing here caches them in sys.modules so thread-pool imports skip DLL init.
    """
    try:
        import pyarrow  # noqa: F401
        import pandas   # noqa: F401
        import sklearn  # noqa: F401
        import sentence_transformers  # noqa: F401
        log.info("ml_libs.preimported")
    except ImportError as exc:
        log.warning("ml_libs.preimport_failed", error=str(exc))


@asynccontextmanager
async def lifespan(app: FastAPI):
    _preimport_ml_libs()  # must run before first request — main thread DLL init
    configure_telemetry()
    await ensure_cache_index()
    log.info("rootscope.startup")
    yield
    await close_opensearch()
    await close_redis()
    log.info("rootscope.shutdown")


app = FastAPI(
    title="RootScope API",
    version="2.0.0",
    description="AI debugging copilot — search Jira/Confluence/GitLab/Docker logs.",
    lifespan=lifespan,
)

# ── Rate limiter ──────────────────────────────────────────────────────────────
app.state.limiter = limiter
app.add_middleware(SlowAPIMiddleware)


@app.exception_handler(RateLimitExceeded)
async def _rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    return JSONResponse(
        status_code=429,
        content={"detail": f"Rate limit exceeded: {exc.detail}"},
    )


# ── CORS ──────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3001"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(health_router.router)
app.include_router(auth_router.router, prefix="/api/auth", tags=["auth"])
app.include_router(workspace_router.router, prefix="/api/workspaces", tags=["workspaces"])
app.include_router(
    data_source_router.router,
    prefix="/api/data-sources",
    tags=["data-sources"],
)
app.include_router(search_router.router, prefix="/api/search", tags=["search"])
app.include_router(query_router.router, prefix="/api/query", tags=["agent"])
app.include_router(stream_router.router, prefix="/api", tags=["streaming"])
app.include_router(
    conversation_router.router,
    prefix="/api/conversations",
    tags=["conversations"],
)
app.include_router(feedback_router.router, prefix="/api", tags=["feedback"])
app.include_router(traces_router.router, prefix="/api/traces", tags=["traces"])
app.include_router(runbook_router.router, prefix="/api/runbooks", tags=["runbooks"])
app.include_router(log_stream_router.router, prefix="/api/log-streams", tags=["log-streams"])
app.include_router(analytics_router.router, prefix="/api/analytics", tags=["analytics"])
app.include_router(cluster_router.router, prefix="/api/clusters", tags=["clusters"])
app.include_router(slack_router.router, prefix="/api/slack", tags=["slack"])
app.include_router(invitation_router.router, prefix="/api/invitations", tags=["invitations"])
app.include_router(webhook_router.router, prefix="/api", tags=["webhooks"])
