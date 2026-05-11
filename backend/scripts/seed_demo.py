"""Demo workspace seed script (Phase 20).

Creates a self-contained demo workspace with:
  - 1 workspace + owner user
  - 3 sample Jira documents (incident, feature, bug)
  - 2 Confluence documents (runbook, architecture note)
  - 3 pre-built runbooks with parameters + investigation steps
  - 1 completed eval run with synthetic metrics

Usage:
    cd backend
    python -m scripts.seed_demo
    python -m scripts.seed_demo --reset   # drop and re-seed
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import uuid
from datetime import datetime, timezone

import structlog

log = structlog.get_logger(__name__)

DEMO_EMAIL = "demo@rootscope.dev"
DEMO_PASSWORD = "RootScope2025!"
DEMO_WORKSPACE = "RootScope Demo"
DEMO_SLUG = "demo"


# ─── Document fixtures ────────────────────────────────────────────────────────

JIRA_DOCS = [
    {
        "title": "PROD-1042: API gateway returning 503 errors",
        "content": (
            "The API gateway started returning 503 Service Unavailable errors at 14:32 UTC. "
            "Upstream service 'order-processor' is timing out after 30s. "
            "Initial investigation shows database connection pool exhausted. "
            "Priority: Critical. Assignee: ops-team."
        ),
        "source_type": "jira",
        "metadata_": {"jira_key": "PROD-1042", "priority": "Critical", "status": "In Progress"},
    },
    {
        "title": "PROD-987: Memory leak in payment service",
        "content": (
            "Payment service heap usage grows ~200MB per hour under normal load. "
            "OOM kills occurring nightly at ~02:00 UTC. "
            "Heap dump analysis points to unbounded cache in TransactionValidator. "
            "Priority: High. Fix: add TTL eviction to cache."
        ),
        "source_type": "jira",
        "metadata_": {"jira_key": "PROD-987", "priority": "High", "status": "In Review"},
    },
    {
        "title": "PROD-1101: Redis cluster failover causes 2m outage",
        "content": (
            "Automatic Redis cluster failover took 2 minutes instead of expected 30 seconds. "
            "During this window, all cache-dependent endpoints returned errors. "
            "Root cause: sentinel quorum settings misconfigured after last maintenance. "
            "Priority: Medium."
        ),
        "source_type": "jira",
        "metadata_": {"jira_key": "PROD-1101", "priority": "Medium", "status": "Done"},
    },
]

CONFLUENCE_DOCS = [
    {
        "title": "Incident Response Runbook — API Gateway",
        "content": (
            "## On-call Runbook: API Gateway\n"
            "### Symptoms\n- 5xx error rate > 1%\n- P99 latency > 2s\n"
            "### Immediate Actions\n"
            "1. Check upstream service health: `kubectl get pods -n production`\n"
            "2. Review connection pool metrics in Grafana dashboard\n"
            "3. Tail gateway logs: `stern api-gateway -n production --tail 200`\n"
            "### Escalation\nPage the platform team if not resolved in 15 minutes."
        ),
        "source_type": "confluence",
        "metadata_": {"space": "OPS", "page_id": "CF-441"},
    },
    {
        "title": "System Architecture — Order Processing Pipeline",
        "content": (
            "## Order Processing Pipeline\n"
            "The pipeline consists of: API Gateway → Order Processor → Payment Service → "
            "Fulfillment Service → Notification Service.\n\n"
            "All services communicate via gRPC with a 10s timeout. "
            "The Order Processor uses PostgreSQL (primary + 2 read replicas). "
            "Redis is used for idempotency keys (TTL: 24h).\n\n"
            "SLO: 99.9% success rate, P99 < 500ms."
        ),
        "source_type": "confluence",
        "metadata_": {"space": "ENG", "page_id": "CF-112"},
    },
]

RUNBOOKS = [
    {
        "name": "Investigate service errors",
        "description": "Systematic investigation of elevated error rates for any service.",
        "query_template": "Why is {{service}} returning {{error_code}} errors? Check recent deployments and dependencies.",
        "parameters": [
            {"name": "service", "description": "Service name", "default": "api-gateway", "required": True},
            {"name": "error_code", "description": "HTTP or gRPC error code", "default": "503", "required": True},
        ],
        "investigation_steps": [
            "What recent deployments or config changes affected {{service}}?",
            "Are there any upstream dependency failures linked to {{error_code}} in {{service}}?",
            "What do the logs show for {{service}} around the time of the incident?",
            "What is the fix or mitigation for this type of {{error_code}} in {{service}}?",
        ],
        "tags": ["incident", "debugging"],
    },
    {
        "name": "Memory leak investigation",
        "description": "Diagnose and resolve memory leak in a service.",
        "query_template": "Investigate memory leak in {{service}}. Current heap growth: {{heap_growth_mb}}MB/hour.",
        "parameters": [
            {"name": "service", "description": "Service experiencing the leak", "default": "payment-service", "required": True},
            {"name": "heap_growth_mb", "description": "Heap growth in MB/hour", "default": "200", "required": False},
        ],
        "investigation_steps": [
            "What known memory leak patterns exist in {{service}}?",
            "Which components or caches are most likely causing unbounded growth in {{service}}?",
            "What JVM/runtime flags or cache eviction policies should be applied to {{service}}?",
        ],
        "tags": ["memory", "performance"],
    },
    {
        "name": "Database connection pool diagnosis",
        "description": "Diagnose connection pool exhaustion in PostgreSQL.",
        "query_template": "Database connection pool exhausted in {{service}}. Max connections: {{max_connections}}.",
        "parameters": [
            {"name": "service", "description": "Service with pool exhaustion", "default": "order-processor", "required": True},
            {"name": "max_connections", "description": "Configured pool max", "default": "100", "required": False},
        ],
        "investigation_steps": [
            "What are the symptoms and causes of connection pool exhaustion in {{service}}?",
            "What queries or transactions are holding connections longest in {{service}}?",
            "What connection pool tuning or connection leak fixes are recommended?",
        ],
        "tags": ["database", "postgres", "incident"],
    },
]


# ─── Seeder ───────────────────────────────────────────────────────────────────

async def seed(reset: bool = False) -> None:
    import hashlib
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

    from sqlalchemy import select as sa_select
    from app.db.postgres import SessionLocal, engine
    from app.models import Base, Document, Runbook, Workspace, WorkspaceMember, User, EvaluationRun
    from app.models.data_source import DataSource
    from app.core.auth import hash_password

    async with engine.begin() as conn:
        if reset:
            log.info("seed.reset_tables")
            await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    async with SessionLocal() as db:
        # Check if already seeded
        existing = await db.scalar(sa_select(Workspace).where(Workspace.slug == DEMO_SLUG))
        if existing and not reset:
            log.info("seed.already_seeded", workspace_id=str(existing.id))
            print(f"Demo workspace already exists (id={existing.id}). Use --reset to re-seed.")
            return

        # ── User ──────────────────────────────────────────────────────────────
        user_id = uuid.uuid4()
        user = User(
            id=user_id,
            email=DEMO_EMAIL,
            password_hash=hash_password(DEMO_PASSWORD),
            name="Demo User",
        )
        db.add(user)

        # ── Workspace ─────────────────────────────────────────────────────────
        ws_id = uuid.uuid4()
        ws = Workspace(
            id=ws_id,
            name=DEMO_WORKSPACE,
            slug=DEMO_SLUG,
            owner_email=DEMO_EMAIL,
            llm_provider="ollama",
            embedding_provider="bge_m3",
            reranker_provider="bge_reranker",
        )
        db.add(ws)

        # ── Membership ────────────────────────────────────────────────────────
        db.add(WorkspaceMember(workspace_id=ws_id, user_id=user_id, role="OWNER"))

        await db.flush()  # get ws_id into DB before FK refs

        # ── Data sources (needed as FK for Documents) ─────────────────────────
        jira_ds_id = uuid.uuid4()
        db.add(DataSource(
            id=jira_ds_id,
            workspace_id=ws_id,
            source_type="jira",
            name="Demo Jira",
            config={"base_url": "https://demo.atlassian.net"},
            credentials_encrypted="demo-placeholder",
        ))
        confluence_ds_id = uuid.uuid4()
        db.add(DataSource(
            id=confluence_ds_id,
            workspace_id=ws_id,
            source_type="confluence",
            name="Demo Confluence",
            config={"base_url": "https://demo.atlassian.net/wiki"},
            credentials_encrypted="demo-placeholder",
        ))

        await db.flush()

        # ── Documents ─────────────────────────────────────────────────────────
        for d in JIRA_DOCS + CONFLUENCE_DOCS:
            ds_id = jira_ds_id if d["source_type"] == "jira" else confluence_ds_id
            meta = d.get("metadata_", {})
            source_id = meta.get("jira_key") or meta.get("page_id") or d["title"][:50]
            content_hash = hashlib.sha256(d["content"].encode()).hexdigest()
            db.add(Document(
                id=uuid.uuid4(),
                workspace_id=ws_id,
                data_source_id=ds_id,
                content=d["content"],
                source_type=d["source_type"],
                source_id=source_id,
                title=d["title"],
                metadata_=meta,
                content_hash=content_hash,
            ))

        # ── Runbooks ──────────────────────────────────────────────────────────
        for rb_data in RUNBOOKS:
            db.add(Runbook(
                id=uuid.uuid4(),
                workspace_id=ws_id,
                created_by=user_id,
                name=rb_data["name"],
                description=rb_data["description"],
                query_template=rb_data["query_template"],
                parameters=rb_data["parameters"],
                investigation_steps=rb_data["investigation_steps"],
                tags=rb_data["tags"],
                is_public=True,
            ))

        # ── Synthetic eval run ────────────────────────────────────────────────
        db.add(EvaluationRun(
            id=uuid.uuid4(),
            workspace_id=ws_id,
            eval_dataset_version="1.0",
            total_queries=40,
            recall_at_1=0.78,
            recall_at_5=0.91,
            recall_at_10=0.95,
            mrr=0.84,
            avg_faithfulness=0.82,
            chunk_size=512,
            embedding_model="bge-m3",
            use_reranker=True,
        ))

        await db.commit()

    print(f"""
========================================
  RootScope demo workspace seeded!
========================================
  Email:     {DEMO_EMAIL}
  Password:  {DEMO_PASSWORD}
  Workspace: {DEMO_WORKSPACE}
========================================
""")
    log.info("seed.done", workspace_id=str(ws_id), user_id=str(user_id))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed RootScope demo data")
    parser.add_argument("--reset", action="store_true", help="Drop and re-create all tables")
    args = parser.parse_args()
    asyncio.run(seed(reset=args.reset))
