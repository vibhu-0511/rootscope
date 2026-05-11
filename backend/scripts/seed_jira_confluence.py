"""
Seed Jira + Confluence documents directly into RootScope DB.
No API token needed — uses content we already know from Jira/Confluence setup.

Run: python -m scripts.seed_jira_confluence
"""
from __future__ import annotations

import asyncio
import hashlib
import sys
import uuid
from datetime import datetime, timezone

import structlog

log = structlog.get_logger(__name__)

ATLASSIAN_BASE = "https://vibhanshudutt0511.atlassian.net"

# ---------------------------------------------------------------------------
# Known Jira content (KAN project)
# ---------------------------------------------------------------------------

JIRA_DOCS = [
    {
        "source_id": "KAN-1",
        "title": "[KAN-1] Epic: AI Debugging Copilot Platform — NexaStack",
        "content": """Epic: AI Debugging Copilot Platform
Build an AI-powered debugging copilot that helps engineering teams diagnose production issues by reasoning over Jira tickets, Confluence docs, GitLab issues, and Docker logs.

Key deliverables:
- Multi-provider LLM factory (Groq/Anthropic/OpenAI/Ollama fallback chain)
- Hybrid retrieval: BGE-M3 dense + BM25 sparse + RRF fusion + cross-encoder reranker
- LangGraph StateGraph agent: rewrite -> retrieve -> generate -> validate
- SSE streaming for real-time token delivery
- Workspace multi-tenancy with Postgres RLS
- Webhook ingestion from Jira, Confluence, GitLab
- Runbooks with parameter substitution and YAML import/export

Status: In Progress. Sprint 4 of 8.
Team: AI Platform (Ravi, Meera), Backend (Ananya, Vikram), DevOps (Arjun, Priya)""",
        "source_url": f"{ATLASSIAN_BASE}/browse/KAN-1",
        "source_type": "jira",
        "metadata": {"status": "In Progress", "priority": "Highest", "project_key": "KAN"},
    },
    {
        "source_id": "KAN-2",
        "title": "[KAN-2] Bug: LangGraph AgentState TypedDict field names mismatch causing KeyError",
        "content": """Bug: LangGraph AgentState TypedDict field names mismatch causing KeyError

Description:
The stream_router.py was initializing AgentState with wrong field names. Used 'answer' instead of 'final_response' and 'retrieved_docs' was missing from initial state dict. This caused KeyError at runtime when the validate node tried to read fields that weren't in the initial state.

Root cause:
AgentState is a TypedDict with strict field names. The stream router was using outdated field names from an earlier version of the schema.

Fix applied:
Updated initial_state in stream_router.py to match AgentState exactly:
- 'answer' -> removed (field is 'final_response')
- Added missing fields: 'reranked_docs', 'draft_response', 'faithfulness_ok', 'tool_calls_log'
- Fixed done event to read from 'final_response' not 'answer'

Status: Done
Resolution: Fixed stream_router.py initial state dict and done event field name.""",
        "source_url": f"{ATLASSIAN_BASE}/browse/KAN-2",
        "source_type": "jira",
        "metadata": {"status": "Done", "priority": "High", "project_key": "KAN"},
    },
    {
        "source_id": "KAN-3",
        "title": "[KAN-3] Bug: FastAPI startup crash — status_code=204 with response body",
        "content": """Bug: FastAPI startup crash — status_code=204 DELETE routes returning body

Description:
Backend failed to start with assertion error: 'Status code 204 must not have a response body'.
Six DELETE route handlers had status_code=204 in their decorator but returned dict bodies.
FastAPI validates this at startup and raises AssertionError.

Affected files:
- conversation_router.py: delete_conversation
- data_source_router.py: delete_data_source
- log_stream_router.py: delete_log_stream
- runbook_router.py: delete_runbook
- invitation_router.py: revoke_invitation, remove_member

Fix applied:
Removed status_code=204 from all 6 DELETE decorators. Changed return type from None to dict. Added return {"deleted": True} to each handler.

Status: Done""",
        "source_url": f"{ATLASSIAN_BASE}/browse/KAN-3",
        "source_type": "jira",
        "metadata": {"status": "Done", "priority": "Critical", "project_key": "KAN"},
    },
    {
        "source_id": "KAN-4",
        "title": "[KAN-4] Bug: SSE stream always returning error fallback message",
        "content": """Bug: SSE stream always returning generic error message instead of real AI answer

Description:
Every chat query returned 'I was unable to generate a response due to an internal error'.
The SSE stream appeared to work (connected, sent events) but the done event always had the error fallback text.

Root cause (4 bugs found):
1. build_graph() called with wrong positional args: build_graph(str(workspace_id), workspace_keys) but function signature is build_graph(db=None, workspace_keys=None)
2. Initial AgentState used 'answer' field which doesn't exist — should be 'final_response'
3. Missing required fields in initial state (reranked_docs, draft_response, faithfulness_ok, tool_calls_log)
4. Done event checked node_output.get('answer') but should check node_output.get('final_response')

Fix:
Fixed all 4 issues in stream_router.py. Also added db parameter to _event_stream function.

Status: Done""",
        "source_url": f"{ATLASSIAN_BASE}/browse/KAN-4",
        "source_type": "jira",
        "metadata": {"status": "Done", "priority": "Critical", "project_key": "KAN"},
    },
    {
        "source_id": "KAN-5",
        "title": "[KAN-5] Bug: HTTP 404 on all /api/* routes — API gateway routing failure",
        "content": """Bug: HTTP 404 on all API routes in production

Description:
All requests to /api/stream, /api/conversations, and other API endpoints return HTTP 404.
Chat feature completely broken for all users. Affected 73% of active users (2,800 users).
P1 incident — see INC-2024-047 post-mortem.

Root cause:
Two issues found:
1. Kong API gateway had upstream named 'api-service' but Kubernetes service was renamed to 'nexastack-api' during naming convention cleanup. Kong returned 404 for all routes pointing to the broken upstream.
2. Frontend was using relative URL '/api/stream' which gets intercepted by Next.js built-in /api routing layer, never reaching the Kong gateway. This masked the real error during initial diagnosis.

Fix applied:
1. Updated Kong declarative config: upstream name api-service -> nexastack-api, applied via deck sync
2. Fixed frontend to use absolute URL from NEXT_PUBLIC_API_URL env var: fetch(`${streamBase}/api/stream`)

Timeline: 14:20 deploy -> 14:22 alert -> 15:40 fix deployed -> 15:44 404 rate drops to baseline

Action items completed:
- Added Kong config validation to CI pipeline
- Fixed frontend to use absolute URLs from env var
- Added synthetic monitors for all critical API paths
- Document Kong naming conventions

Status: Done
See also: INC-2024-047 post-mortem in Confluence""",
        "source_url": f"{ATLASSIAN_BASE}/browse/KAN-5",
        "source_type": "jira",
        "metadata": {"status": "Done", "priority": "Critical", "project_key": "KAN"},
    },
    {
        "source_id": "KAN-6",
        "title": "[KAN-6] Bug: PostgreSQL connection pool exhaustion under concurrent load",
        "content": """Bug: Database connection pool exhausted — P1 incident

Description:
All API requests started failing with sqlalchemy.exc.TimeoutError during Monday morning peak traffic.
Connection pool showed 498/500 connections in use, most in 'idle in transaction' state.
81% of users affected. P1 incident — see INC-2024-051 post-mortem.

Root cause:
SQLAlchemy async sessions not being properly closed in several route handlers.
When using AsyncSession as FastAPI dependency, missing try/finally meant connections held open
on exception paths. Under 150+ RPS Monday load, connections accumulated faster than reclaimed.

Broken pattern found in 4 handlers:
  @router.get('/conversations/{id}')
  async def get_conversation(db: AsyncSession = Depends(get_db)):
      result = await db.execute(...)
      return result.scalar()  # if this throws, db never closes

Fixed pattern:
  from app.api.deps import DBSession
  async def get_conversation(db: DBSession):  # uses yield + try/finally

The DBSession annotated dependency uses yield with try/finally ensuring session always closes.

Fix:
Migrated all route handlers to use DBSession annotated dependency.
Added linter rule to ban bare AsyncSession = Depends(get_db).
Changed connection pool alert threshold from 95% to 70%.

Status: Done
See also: INC-2024-051 post-mortem in Confluence""",
        "source_url": f"{ATLASSIAN_BASE}/browse/KAN-6",
        "source_type": "jira",
        "metadata": {"status": "Done", "priority": "Critical", "project_key": "KAN"},
    },
    {
        "source_id": "KAN-7",
        "title": "[KAN-7] Bug: Silent LLM provider failure — AI always returns generic error message",
        "content": """Bug: AI chat returning 'I was unable to generate a response' for 6.5 hours silently

Description:
AI Engine silently failed for 6.5 hours after Groq API key rotation.
All queries returned generic fallback message with HTTP 200 status.
47 support tickets filed. 2 customers downgraded. P2 incident — see INC-2024-055.

Root cause (2 bugs):
Bug 1: LLM factory resolved wrong model name for Groq provider.
Factory used settings.ollama_llm_model ('llama3.2:3b') as model name regardless of provider.
When provider=groq, passing 'llama3.2:3b' → Groq HTTP 404 (model doesn't exist in Groq).

Bug 2: Silent exception swallowing in generate node.
try/except Exception caught the 404, logged it, but returned fallback message with HTTP 200.
Datadog error rate monitor showed nothing anomalous. 5+ hours to detect via support tickets.

Fix:
1. Provider-aware model resolution in factory.py:
   if effective_provider == 'groq': effective_model = 'llama-3.3-70b-versatile'
   if effective_provider == 'anthropic': effective_model = 'claude-3-5-sonnet-20241022'
   if effective_provider == 'openai': effective_model = 'gpt-4o'

2. Added Datadog log-based monitor on agent.generate_failed events
3. Added /health/llm endpoint for live LLM round-trip testing
4. Added automated smoke test after API key rotation

Model name mapping (IMPORTANT):
- groq: llama-3.3-70b-versatile (default), llama-3.1-8b-instant (small)
- anthropic: claude-3-5-sonnet-20241022 (default), claude-3-haiku-20240307 (small)
- openai: gpt-4o (default), gpt-4o-mini (small)
- ollama: llama3.2:3b from env var

Status: Done
See also: INC-2024-055 post-mortem in Confluence""",
        "source_url": f"{ATLASSIAN_BASE}/browse/KAN-7",
        "source_type": "jira",
        "metadata": {"status": "Done", "priority": "High", "project_key": "KAN"},
    },
    {
        "source_id": "KAN-8",
        "title": "[KAN-8] Bug: JWT token expiry race condition — users logged out mid-session",
        "content": """Bug: JWT token expiry race condition causing random logouts

Description:
Users randomly logged out mid-session. Browser showed 401 responses on API calls.
Issue was intermittent and hard to reproduce in staging.

Root cause:
JWT_EXPIRY_MINUTES was set to 10080 (7 days) but the token validation used < instead of <=
for expiry comparison. Combined with clock skew between services (up to 2 seconds), tokens
at the exact expiry boundary were rejected.

Additionally, the refresh token endpoint had a race condition: two simultaneous requests
could both read the same refresh token as valid and both issue new tokens, but only the
second write would persist, invalidating the first new token immediately.

Fix:
1. Changed expiry check: token.exp < now -> token.exp <= now (inclusive boundary)
2. Added database-level unique constraint on refresh token to prevent double-issue
3. Added 30-second clock skew tolerance (leeway) to JWT validation
4. Added Redis-based refresh token lock: SETNX rs:refresh:{token_hash} 1 EX 5

Status: Done""",
        "source_url": f"{ATLASSIAN_BASE}/browse/KAN-8",
        "source_type": "jira",
        "metadata": {"status": "Done", "priority": "High", "project_key": "KAN"},
    },
    {
        "source_id": "KAN-9",
        "title": "[KAN-9] Bug: Celery task queue memory leak — workers OOM after 24 hours",
        "content": """Bug: Celery workers running out of memory after ~24 hours uptime

Description:
Celery ingestion workers consumed increasing memory over time, eventually hitting OOM limits
and being killed by Kubernetes. This caused pending sync jobs to be lost.

Root cause:
Two issues combined:
1. Large document content was being stored as Python objects in Celery task result backend
   (Redis). With result_expires not set, results accumulated indefinitely.
2. The ingestion pipeline was loading entire documents into memory for embedding,
   then keeping references in local variables that weren't garbage collected due to
   circular references between Document ORM objects.

Fix:
1. Set CELERY_RESULT_EXPIRES=3600 (1 hour) in config
2. Added worker_max_tasks_per_child=100 to force worker restart after 100 tasks
3. Fixed circular reference in ingestion pipeline: explicitly delete doc objects after processing
4. Added memory limit alerts in Datadog: alert when worker RSS > 1GB

Status: Done""",
        "source_url": f"{ATLASSIAN_BASE}/browse/KAN-9",
        "source_type": "jira",
        "metadata": {"status": "Done", "priority": "High", "project_key": "KAN"},
    },
    {
        "source_id": "KAN-10",
        "title": "[KAN-10] Bug: Settings cache not picking up .env changes after server restart",
        "content": """Bug: get_settings() returning stale values after .env file changes

Description:
After updating .env file and restarting uvicorn with --reload, the settings were not
picking up the new values. Specifically, DEFAULT_LLM_PROVIDER and GROQ_API_KEY changes
had no effect even after server restart.

Root cause:
get_settings() uses @lru_cache decorator. When uvicorn --reload detects file changes,
it reloads .py files but does NOT restart the Python process. The lru_cache persists
across reloads because it's module-level state. The old settings object (with old env values)
remains cached and returned on all subsequent calls.

Fix:
Created start_server.ps1 wrapper script that sets env vars at OS level before launching uvicorn:
  $env:DEFAULT_LLM_PROVIDER = 'groq'
  $env:GROQ_API_KEY = 'gsk_...'
  uvicorn app.main:app --host 0.0.0.0 --port 8002 --reload

This ensures env vars are set at process level before any @lru_cache call, so even if
.env changes aren't picked up, the env vars are always correct.

Long-term fix: Consider using dynaconf or python-decouple which support live reload.

Status: Done""",
        "source_url": f"{ATLASSIAN_BASE}/browse/KAN-10",
        "source_type": "jira",
        "metadata": {"status": "Done", "priority": "Medium", "project_key": "KAN"},
    },
]

# ---------------------------------------------------------------------------
# Known Confluence content
# ---------------------------------------------------------------------------

CONFLUENCE_DOCS = [
    {
        "source_id": "page_393217",
        "title": "INC-2024-047: API Gateway 404 Cascade (P1)",
        "content": """Post-mortem: INC-2024-047 API Gateway 404 Cascade P1

Date: 2024-11-15. Duration: 2 hours 14 minutes. Severity: P1. Jira: KAN-5.

Summary: Deployment of api-gateway v2.4.1 introduced misconfigured Kong route causing all requests to /api/stream and /api/conversations to return HTTP 404. 73% of active users (2,800) unable to use AI chat feature.

Impact: ~2,800 users affected, ~$4,200 revenue risk, SLA breach.

Root Cause: Kubernetes service renamed from 'api-service' to 'nexastack-api' during naming convention cleanup. Kong declarative config still referenced old upstream name 'api-service' which no longer resolved. Kong returned 404 for all routes pointing to broken upstream.

Additionally, frontend was using relative URL '/api/stream' intercepted by Next.js /api routing layer, masking the real error for 33 minutes.

Timeline: 14:20 deploy -> 14:22 alert -> 14:55 Arjun joins -> 15:10 root cause found -> 15:40 hotfix deployed -> 15:44 404 rate drops.

Fix: Updated Kong config upstream name api-service -> nexastack-api. Applied via 'deck sync'. Frontend updated to use absolute URL from NEXT_PUBLIC_API_URL env var.

Lessons learned:
1. Rename cascades kill production. Renaming k8s service must trigger review of all downstream configs (Kong, service mesh, DNS).
2. Relative URLs dangerous in Next.js. /api/* paths intercepted by Next.js built-in routing. All backend API calls must use absolute URLs.
3. Synthetic monitors save time. Alert fired in 2 minutes automatically.

Action items: All completed. Kong config validation added to CI. Frontend absolute URLs enforced. Pre-deployment checklist created.""",
        "source_url": f"{ATLASSIAN_BASE}/wiki/spaces/SD/pages/393217",
        "source_type": "confluence",
        "metadata": {"space_key": "SD", "incident_id": "INC-2024-047"},
    },
    {
        "source_id": "page_65766",
        "title": "INC-2024-051: Database Connection Pool Exhaustion (P1)",
        "content": """Post-mortem: INC-2024-051 Database Connection Pool Exhaustion P1

Date: 2024-11-18. Duration: 1 hour 47 minutes. Severity: P1. Jira: KAN-6.

Summary: PostgreSQL connection pool on primary Aurora exhausted during peak traffic. All API requests requiring database access timed out with sqlalchemy.exc.TimeoutError. Root cause: missing db.close() in async route handlers causing connections held open under concurrent load.

Impact: ~3,100 users (81% DAU), 94% of authenticated API calls failed, ~$6,800 revenue impact, SLA credits issued to 2 enterprise customers.

Root Cause: SQLAlchemy async sessions not properly closed in route handlers. Pattern: 'async def handler(db: AsyncSession = Depends(get_db))' does not guarantee session closure on exception paths. Under 150+ RPS Monday morning load, connections accumulated (498/500 in 'idle in transaction' state).

Broken pattern:
@router.get('/conversations/{id}')
async def get_conversation(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Conversation).where(...))
    return result.scalar()  # if this throws, db never closes

Fixed pattern using DBSession annotated dependency with try/finally:
async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()

Timeline: 09:12 traffic spike -> 09:14 alert -> 09:24 498/500 connections -> 09:40 leak found -> 10:22 fix deployed -> 10:26 connection count drops to 43/500.

Action items: All completed. All handlers migrated to DBSession. Linter rule added. Connection pool alert at 70% (was 95%). Grafana dashboard added.""",
        "source_url": f"{ATLASSIAN_BASE}/wiki/spaces/SD/pages/65766",
        "source_type": "confluence",
        "metadata": {"space_key": "SD", "incident_id": "INC-2024-051"},
    },
    {
        "source_id": "page_327722",
        "title": "INC-2024-055: Silent LLM Provider Failure (P2)",
        "content": """Post-mortem: INC-2024-055 Silent LLM Provider Failure P2

Date: 2024-11-20. Duration: 6 hours 31 minutes. Severity: P2. Jira: KAN-7.

Summary: AI Engine silently failed for 6.5 hours. All queries returned 'I was unable to generate a response due to an internal error' with HTTP 200 status. No external alert fired. 47 support tickets filed. Root cause: wrong model name passed to Groq + broad exception handler swallowed error.

Impact: 100% of AI chat users (~1,900), 47 support tickets, 2 customers downgraded.

Root Cause Bug 1 - Wrong model name: LLM factory always used ollama_llm_model ('llama3.2:3b') as model name regardless of provider. When provider=groq, Groq API returned HTTP 404 (model not found).

Root Cause Bug 2 - Silent exception swallow: Generate node caught all exceptions and returned fallback message with HTTP 200. Datadog error rate monitor showed nothing. MTTD was 5+ hours (support tickets).

Detection failure: No alert configured on agent.generate_failed log events. Fallback response returned HTTP 200 so error rate monitors were clean.

Fix: Provider-aware model resolution added to factory.py. Groq -> llama-3.3-70b-versatile. Anthropic -> claude-3-5-sonnet-20241022. OpenAI -> gpt-4o. Ollama -> llama3.2:3b.

Datadog log-based monitor added on agent.generate_failed events. /health/llm endpoint added.

Lessons learned:
1. Fallback responses returning HTTP 200 are invisible to monitors.
2. Broad exception handlers kill observability.
3. Model names are provider-specific. Factory must be provider-aware.
4. API key rotation must be followed by automated smoke test.""",
        "source_url": f"{ATLASSIAN_BASE}/wiki/spaces/SD/pages/327722",
        "source_type": "confluence",
        "metadata": {"space_key": "SD", "incident_id": "INC-2024-055"},
    },
    {
        "source_id": "page_65744",
        "title": "Engineering Architecture & Design — NexaStack",
        "content": """NexaStack Engineering Architecture

NexaStack is a B2B developer platform providing AI-powered code review, automated deployment pipelines, and real-time observability. Serves 400+ companies.

Core Services:
- API Gateway: Kong + Nginx — ingress, JWT auth, rate limiting
- Auth Service: FastAPI + PostgreSQL — OAuth 2.0, JWT issuance, session management
- Pipeline Service: Celery + Redis + Docker — CI/CD orchestration, build queuing
- AI Engine: Python + LangGraph + Groq — LLM-powered code analysis, PR review
- Billing Service: Node.js + Stripe — subscription management, usage metering
- Notification Service: Go + NATS — Slack/email/PagerDuty alerting
- Data Platform: Kafka + ClickHouse — event streaming, analytics pipeline

Infrastructure:
- Cloud: AWS EKS (Kubernetes 1.29) across us-east-1 and eu-west-1
- Databases: PostgreSQL 15 (RDS Aurora), Redis 7 (ElastiCache), ClickHouse (self-hosted)
- Search: OpenSearch 2.11 for full-text and vector search
- Observability: Datadog APM, Grafana dashboards, PagerDuty on-call rotation
- Deployments: ArgoCD GitOps, Helm charts, GitHub Actions""",
        "source_url": f"{ATLASSIAN_BASE}/wiki/spaces/SD/pages/65744",
        "source_type": "confluence",
        "metadata": {"space_key": "SD"},
    },
    {
        "source_id": "page_327743",
        "title": "Runbook: API Gateway 404 / Routing Failure",
        "content": """Runbook: API Gateway 404 Routing Failure

When to use: PagerDuty fires API 4xx Rate Elevated. Users report 404 on /api/* endpoints. Chat feature broken for all users.

Step 1: Confirm scope
curl -s -o /dev/null -w "%{http_code}" -H "Authorization: Bearer $TOKEN" https://api.nexastack.io/api/stream -X POST
Expected: 200 or 400 (auth). If 404: routing is broken.

Step 2: Check Kong Gateway Health
kubectl get pods -n nexastack-prod -l app=kong
kubectl exec -it kong-gateway-pod -n nexastack-prod -- curl -s http://localhost:8001/upstreams | jq '.data[].name'

Key things to check: Is upstream named 'nexastack-api' (not old name 'api-service')?

Step 3: Check Kubernetes Service
kubectl get services -n nexastack-prod | grep nexastack-api
kubectl get endpoints nexastack-api -n nexastack-prod

Step 4: Fix Kong Config Mismatch
deck sync --kong-addr http://localhost:8001 -s kong.yaml

Step 5: Check Next.js Frontend
If users report 404 from browser but backend curl succeeds, frontend may use relative URLs.
Check NEXT_PUBLIC_API_URL env var is set. Relative /api/stream is intercepted by Next.js.

Common root causes (by frequency):
1. Kong upstream name mismatch after k8s service rename -> deck sync with corrected config
2. Backend pods crashed -> kubectl rollout restart deployment/nexastack-api
3. Frontend using relative /api/* URL -> check NEXT_PUBLIC_API_URL, rebuild frontend""",
        "source_url": f"{ATLASSIAN_BASE}/wiki/spaces/SD/pages/327743",
        "source_type": "confluence",
        "metadata": {"space_key": "SD"},
    },
    {
        "source_id": "page_393260",
        "title": "Runbook: LLM Provider Fallback Activation",
        "content": """Runbook: LLM Provider Fallback Activation

When to use: AI chat returns 'I was unable to generate a response'. agent.generate_failed alert fires. GET /health/llm returns non-200. Provider status pages show outage.

Step 1: Identify failing provider
curl -s https://api.nexastack.io/health/llm | jq .
Check logs: kubectl logs deployment/ai-engine -n nexastack-prod | grep agent.generate_failed

Step 2: Check provider status pages
Groq: status.groq.com
Anthropic: status.anthropic.com
OpenAI: status.openai.com

Step 3: Verify API key
curl -s https://api.groq.com/openai/v1/models -H "Authorization: Bearer $GROQ_KEY"
Expected: JSON list including 'llama-3.3-70b-versatile'

Step 4: Activate Ollama fallback (if Groq down >30 min)
kubectl set env deployment/ai-engine -n nexastack-prod DEFAULT_LLM_PROVIDER=ollama
Warning: Ollama is ~8s latency vs ~0.3s Groq.

Step 5: Wrong model name fix
Groq -> llama-3.3-70b-versatile
Anthropic -> claude-3-5-sonnet-20241022
OpenAI -> gpt-4o
Ollama -> llama3.2:3b (from OLLAMA_LLM_MODEL env var)

Provider model name table:
groq: default=llama-3.3-70b-versatile, small=llama-3.1-8b-instant
anthropic: default=claude-3-5-sonnet-20241022, small=claude-3-haiku-20240307
openai: default=gpt-4o, small=gpt-4o-mini""",
        "source_url": f"{ATLASSIAN_BASE}/wiki/spaces/SD/pages/393260",
        "source_type": "confluence",
        "metadata": {"space_key": "SD"},
    },
    {
        "source_id": "page_229801",
        "title": "README — RootScope Overview",
        "content": """RootScope: AI-powered debugging copilot

Paste an error, get a root-cause analysis with citations from Jira, Confluence, GitLab, and live Docker logs.

All 20 phases complete:
Phase 1: Auth (argon2 + JWT cookies + Postgres RLS)
Phase 2: Workspace multi-tenancy
Phase 3: Pluggable LLM/embedding/reranker providers
Phase 4: Document chunking + contextual retrieval
Phase 5: Hybrid search (BGE-M3 dense + BM25 sparse + RRF + reranker)
Phase 6: Multi-turn conversations
Phase 7: LangGraph ReAct agent (rewrite -> retrieve -> generate -> validate)
Phase 8: SSE streaming with real-time token events
Phase 9: Thumbs-up/down feedback + boost score propagation
Phase 10: Webhook ingestion (Jira, Confluence, GitLab) with HMAC replay protection
Phase 11: Runbooks with parameter substitution + YAML import/export
Phase 12: Docker log ingestion + vector search
Phase 13: Code context (tree-sitter AST parsing)
Phase 14: Incident timelines
Phase 15: RAGAS evaluation + CI quality gate
Phase 16: HDBSCAN document clustering with LLM-generated labels
Phase 17: Slack bot (/rs <query>)
Phase 18: Workspace invitations + member role management
Phase 19: Investigation subgraph (sequential multi-step runbooks)
Phase 20: MCP server (stdio + SSE)

Stack:
Backend: FastAPI + LangGraph + PostgreSQL (pgvector) + OpenSearch + Redis + Celery
Frontend: Next.js 14 App Router + TypeScript + Tailwind + shadcn/ui
AI: Multi-provider LLM factory (Groq/Anthropic/OpenAI/Ollama fallback) + BGE-M3 + BGE-reranker""",
        "source_url": f"{ATLASSIAN_BASE}/wiki/spaces/SD/pages/229801",
        "source_type": "confluence",
        "metadata": {"space_key": "SD"},
    },
    {
        "source_id": "page_393289",
        "title": "ADR-0001: Pluggable LLM/Embedding/Reranker Provider Abstraction",
        "content": """ADR-0001: Pluggable LLM/Embedding/Reranker Provider Abstraction. Status: Accepted.

Context: RootScope must work for teams with zero budget (free Ollama stack) and for enterprises (Anthropic/OpenAI). Hard-coding any provider creates vendor lock-in.

Decision: All LLM, embedding, and reranker calls go through LLMProvider, EmbeddingProvider, RerankerProvider ABCs. Provider resolved per-workspace via factory.get_*_provider() with 3-tier fallback:
Tier 1: Workspace-configured provider (user's own API key)
Tier 2: Groq free tier (if GROQ_API_KEY set)
Tier 3: Ollama (always available locally, zero cost)

Model names are resolved per-provider:
groq: llama-3.3-70b-versatile (default), llama-3.1-8b-instant (small)
anthropic: claude-3-5-sonnet-20241022 (default), claude-3-haiku-20240307 (small)
openai: gpt-4o (default), gpt-4o-mini (small)
ollama: llama3.2:3b (from env var)

Consequences:
+ Adding new provider = one new class, no other changes
+ Free stack works with zero API keys
+ Paid providers give 90% cost reduction via Anthropic prompt caching
- Local BGE-M3 download ~1.1GB on first run
- Factory model-name mapping must stay in sync with provider APIs

Key learning from INC-2024-055: Passing wrong model name to Groq (e.g. 'llama3.2:3b') causes silent HTTP 404. Factory must be provider-aware.""",
        "source_url": f"{ATLASSIAN_BASE}/wiki/spaces/SD/pages/393289",
        "source_type": "confluence",
        "metadata": {"space_key": "SD"},
    },
    {
        "source_id": "page_393310",
        "title": "ADR-0002: Hybrid Retrieval (Dense + Sparse + Reranker)",
        "content": """ADR-0002: Hybrid Retrieval (Dense + Sparse + Reranker). Status: Accepted.

Context: Pure vector search misses exact keyword matches (stack trace class names, ticket IDs). Pure BM25 misses semantic synonyms. Neither alone meets Recall@5 > 0.85 target.

Decision: Three-stage retrieval pipeline:
Stage 1 - Recall: BGE-M3 dense (pgvector HNSW) + BM25 sparse (OpenSearch) fused via RRF (k=60) -> top 50
Stage 2 - Optional ColBERT: BGE-M3 multi-vector late interaction on top 50 -> top 30
Stage 3 - Precision: BGE-reranker-v2-m3 cross-encoder -> top 10 returned to LLM

RRF score formula: 1.0 / (k + rank) where k=60. Merge by summing scores from dense + sparse rankings.

Query-side enhancements:
- HyDE: Generate hypothetical answer, embed it, use for retrieval
- Multi-query rewriting: Expand into 3-5 variants, RRF-merge results
- Parent-child chunking: Embed small chunks (256 tokens), retrieve parent (1024 tokens) for LLM

Consequences:
+ +15-25% Recall@5 vs vector-only baseline (RAGAS verified)
+ Free stack (BGE-M3 + BGE-reranker local) achieves same quality as paid providers
+ Graceful degradation: OpenSearch down -> falls back to vector-only
- Reranker adds ~200ms latency on CPU (P95 still < 800ms)
- OpenSearch required for BM25""",
        "source_url": f"{ATLASSIAN_BASE}/wiki/spaces/SD/pages/393310",
        "source_type": "confluence",
        "metadata": {"space_key": "SD"},
    },
    {
        "source_id": "page_327765",
        "title": "ADR-0003: LangGraph StateGraph over Plain ReAct",
        "content": """ADR-0003: LangGraph StateGraph over Plain ReAct. Status: Accepted.

Context: Plain LangChain ReAct parses tool calls from LLM text output — fragile, high hallucination rate, no state checkpointing.

Decision: Use LangGraph StateGraph with native function calling (structured JSON tool calls).

Graph topology:
START -> rewrite_query -> retrieve -> generate -> validate -> END
                                         ^ retry (max 2x)    v bad citations
                                         <-------------------

Graph nodes:
- rewrite_query: Expand query into 3-5 variants using LLM (HyDE / multi-query)
- retrieve: Run hybrid search pipeline, return top-10 reranked docs
- generate: Call LLM with system prompt + context docs -> draft response
- validate: Check citations valid, extract [N] refs, clean response
- _should_retry: Conditional edge: retry generate if citations invalid, max 2x

AgentState TypedDict fields:
query, workspace_id, conversation_history, rewritten_queries, retrieved_docs,
reranked_docs, draft_response, citations, final_response, faithfulness_ok,
retry_count, tool_calls_log

Comparison vs Plain ReAct:
- Tool calls: text parsed (fragile) vs structured JSON (typed Pydantic)
- Retry logic: ad-hoc vs built-in conditional edges
- State: implicit in prompt vs typed TypedDict inspectable
- Checkpointing: none vs native (resumable across reconnects)

Consequences:
+ Structured tool calls reduce hallucination
+ Retry loop built into graph edges (max 2 retries)
+ Typed state makes debugging straightforward""",
        "source_url": f"{ATLASSIAN_BASE}/wiki/spaces/SD/pages/327765",
        "source_type": "confluence",
        "metadata": {"space_key": "SD"},
    },
    {
        "source_id": "page_196839",
        "title": "ADR-0004: Postgres Row-Level Security for Tenant Isolation",
        "content": """ADR-0004: Postgres Row-Level Security for Tenant Isolation. Status: Accepted.

Context: App-layer WHERE workspace_id = $1 is single-layer defense. A bug (missing filter, SQL injection, LangGraph tool call) could expose cross-tenant data.

Decision: Enable Postgres RLS on every workspace-scoped table.

RLS Policy:
CREATE POLICY workspace_isolation ON documents
    USING (workspace_id::text = current_setting('app.workspace_id', true));
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;

Per-request middleware:
async def set_workspace_context(db, workspace_id):
    await db.execute(text("SET LOCAL app.workspace_id = :wid"), {"wid": workspace_id})
    # SET LOCAL scopes to current transaction, auto-resets on commit/rollback

DB Role: rootscope_app runs without BYPASSRLS. Only rootscope_admin (migration user) has BYPASSRLS.

Why this matters:
- Forgotten filter returns empty results (safe-fail) instead of all rows
- SQL injection constrained to current tenant's rows
- LangGraph tool bypassing app-layer filters still hits DB-layer enforcement

Consequences:
+ Cross-tenant leak impossible at DB layer even with app bugs
+ Zero performance overhead (uses same workspace_id index)
+ Safe-fail: missing SET LOCAL -> empty results, not data breach
- Must SET LOCAL at start of every transaction
- Integration tests must set workspace context""",
        "source_url": f"{ATLASSIAN_BASE}/wiki/spaces/SD/pages/196839",
        "source_type": "confluence",
        "metadata": {"space_key": "SD"},
    },
    {
        "source_id": "page_229822",
        "title": "ADR-0005: Anthropic Contextual Retrieval at Ingestion Time",
        "content": """ADR-0005: Anthropic Contextual Retrieval at Ingestion Time. Status: Accepted.

Context: Chunks lose surrounding context after splitting. 'The fix was applied in this commit' is meaningless without knowing which fix. This degrades retrieval precision.

Decision: At ingestion time, for each chunk, call small LLM to generate 2-3 sentence contextual prefix describing the chunk's position in its parent document.

Example:
Before: 'The fix was applied in commit a3f9b2c. The deploy rolled out at 16:10 UTC.'
After prefix: 'This chunk is from post-mortem INC-2024-047 (API Gateway 404 Cascade). Incident affected 2,800 users. This section describes resolution. | The fix was applied in commit a3f9b2c.'

Implementation:
embed_text = f'{contextual_prefix}\n\n{chunk_content}'
doc.contextual_prefix = contextual_prefix
doc.embedding = await embedder.embed(embed_text)

Cost optimization - cache by content hash:
content_hash = sha256(chunk_content).hexdigest()
if cached_prefix exists: return it  # zero LLM cost

With Anthropic prompt caching: generation cost ~$1.02 per million tokens amortized.
Falls back gracefully to no prefix if LLM unavailable.

Consequences:
+ +20% context_precision on RAGAS eval (Anthropic benchmarks)
+ Cache-by-hash: re-ingestion of unchanged docs = zero extra cost
+ Better answers for follow-up questions ('what did they do about it?')
- Increases ingestion latency by ~500ms per chunk""",
        "source_url": f"{ATLASSIAN_BASE}/wiki/spaces/SD/pages/229822",
        "source_type": "confluence",
        "metadata": {"space_key": "SD"},
    },
]


async def seed_documents() -> None:
    from sqlalchemy import select, text

    from app.config import get_settings
    from app.db.postgres import SessionLocal
    from app.models import DataSource, SyncState, Workspace, WorkspaceMember
    from app.models.document import Document
    from app.providers.embedding.factory import get_embedding_provider

    settings = get_settings()

    async with SessionLocal() as db:
        # Get first workspace
        ws = await db.scalar(select(Workspace).limit(1))
        if not ws:
            print("[ERR] No workspace found. Run seed_demo.py first.")
            sys.exit(1)
        workspace_id = ws.id
        print(f"[OK] Workspace: {ws.name} ({workspace_id})")

        # Set RLS context
        await db.execute(text(f"SET LOCAL app.workspace_id = '{workspace_id}'"))

        # Create or get Jira data source
        jira_ds = await db.scalar(
            select(DataSource).where(
                DataSource.workspace_id == workspace_id,
                DataSource.source_type == "jira",
            )
        )
        if not jira_ds:
            from app.core.security import get_cipher
            cipher = get_cipher()
            creds_str = str({"username": "vibhanshu.dutt.0511@gmail.com", "token": "seeded"})
            jira_ds = DataSource(
                id=uuid.uuid4(),
                workspace_id=workspace_id,
                source_type="jira",
                name="NexaStack Jira (KAN)",
                config={"base_url": ATLASSIAN_BASE, "project_key": "KAN"},
                credentials_encrypted=cipher.encrypt(creds_str),
                webhook_secret="seeded-secret",
            )
            db.add(jira_ds)
            db.add(SyncState(data_source_id=jira_ds.id))
            await db.flush()
            print(f"[OK] Jira data source created: {jira_ds.id}")
        else:
            print(f"[INFO] Jira data source exists: {jira_ds.id}")

        # Create or get Confluence data source
        conf_ds = await db.scalar(
            select(DataSource).where(
                DataSource.workspace_id == workspace_id,
                DataSource.source_type == "confluence",
            )
        )
        if not conf_ds:
            from app.core.security import get_cipher
            cipher = get_cipher()
            creds_str = str({"username": "vibhanshu.dutt.0511@gmail.com", "token": "seeded"})
            conf_ds = DataSource(
                id=uuid.uuid4(),
                workspace_id=workspace_id,
                source_type="confluence",
                name="NexaStack Confluence (SD)",
                config={"base_url": ATLASSIAN_BASE, "space_key": "SD"},
                credentials_encrypted=cipher.encrypt(creds_str),
                webhook_secret="seeded-secret-conf",
            )
            db.add(conf_ds)
            db.add(SyncState(data_source_id=conf_ds.id))
            await db.flush()
            print(f"[OK] Confluence data source created: {conf_ds.id}")
        else:
            print(f"[INFO] Confluence data source exists: {conf_ds.id}")

        await db.commit()

        # Get embedding provider
        print("\n[INFO] Loading embedding provider (BGE-M3 or fallback)...")
        try:
            embedder = get_embedding_provider()
            print(f"[OK] Embedder: {type(embedder).__name__}")
        except Exception as e:
            print(f"[WARN] Embedder load failed: {e}. Using zero embeddings (search will degrade).")
            embedder = None

        # Seed documents
        all_docs = (
            [(d, jira_ds.id) for d in JIRA_DOCS]
            + [(d, conf_ds.id) for d in CONFLUENCE_DOCS]
        )

        inserted = 0
        skipped = 0

        for doc_data, ds_id in all_docs:
            content = doc_data["content"]
            content_hash = hashlib.sha256(content.encode()).hexdigest()

            # Check if already exists
            existing = await db.scalar(
                select(Document).where(
                    Document.workspace_id == workspace_id,
                    Document.content_hash == content_hash,
                )
            )
            if existing:
                skipped += 1
                continue

            # Generate embedding
            embedding = None
            if embedder:
                try:
                    result = await embedder.embed(content)
                    embedding = result.dense if result else None
                except Exception as e:
                    print(f"  [WARN] Embed failed for {doc_data['source_id']}: {e}")

            doc = Document(
                id=uuid.uuid4(),
                workspace_id=workspace_id,
                data_source_id=ds_id,
                source_id=doc_data["source_id"],
                source_type=doc_data["source_type"],
                title=doc_data["title"],
                content=content,
                source_url=doc_data.get("source_url"),
                metadata_=doc_data.get("metadata", {}),
                content_hash=content_hash,
                embedding=embedding,
                chunk_index=0,
                total_chunks=1,
                chunk_tokens=len(content.split()),
                boost_score=1.0,
            )
            db.add(doc)
            inserted += 1
            print(f"  [+] {doc_data['source_id']}: {doc_data['title'][:60]}")

        await db.commit()
        print(f"\n[DONE] Inserted {inserted} documents, skipped {skipped} (already exist)")
        print(f"       Jira DS: {jira_ds.id}")
        print(f"       Confluence DS: {conf_ds.id}")
        print("\nRootScope can now answer questions about:")
        print("  - KAN-1 to KAN-10 Jira tickets")
        print("  - INC-2024-047, 051, 055 post-mortems")
        print("  - ADR-0001 to ADR-0005 architecture decisions")
        print("  - API Gateway + LLM runbooks")
        print("  - RootScope architecture (stack, phases, components)")


if __name__ == "__main__":
    asyncio.run(seed_documents())
