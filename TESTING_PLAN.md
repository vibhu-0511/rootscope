# RootScope — Production Testing Plan

**Audience:** Engineer / Sonnet-agent executing the test plan.
**Goal:** Verify all 20 phases work end-to-end, generate sample data, and provide manual verification steps.

This document is the **single source of truth** for testing. Follow sections in order.

---

## Table of Contents

1. [Prerequisites](#1-prerequisites)
2. [Pre-Flight Fixes (known bugs blocking tests)](#2-pre-flight-fixes)
3. [Environment Setup](#3-environment-setup)
4. [Seed Sample Data](#4-seed-sample-data)
5. [Automated Test Suite — Tests to Write](#5-automated-test-suite)
6. [Run Existing Automated Tests](#6-run-existing-automated-tests)
7. [Manual Smoke Test Checklist (per phase)](#7-manual-smoke-test-checklist)
8. [Production Readiness Gate](#8-production-readiness-gate)
9. [Troubleshooting](#9-troubleshooting)

---

## 1. Prerequisites

### Required software

| Tool | Version | Verify |
|------|---------|--------|
| Python | ≥ 3.11 | `python --version` |
| Node.js | ≥ 20 | `node --version` |
| Docker | ≥ 24 (with Compose) | `docker --version && docker compose version` |
| Git | any recent | `git --version` |

### Required services (run via Docker)

- PostgreSQL 16 with `pgvector` extension
- Redis 7+
- OpenSearch 2.x (optional — fallback exists)
- Ollama (optional — for offline LLM)

### Python deps (one-time)

```bash
cd backend
python -m venv .venv
. .venv/Scripts/activate          # Windows
# or: source .venv/bin/activate   # Linux/Mac
pip install -e .
pip install pytest pytest-asyncio httpx testcontainers[postgres,redis] hypothesis
```

### Node deps (one-time)

```bash
cd frontend
npm install
```

---

## 2. Pre-Flight Fixes

These bugs were found during test-plan authoring. **Fix before running anything.**

### Fix 2.1 — `seed_demo.py` uses wrong User field name

**File:** `backend/scripts/seed_demo.py` (around line 185)

```python
# BEFORE (broken)
hashed_password=hash_password(DEMO_PASSWORD),

# AFTER
password_hash=hash_password(DEMO_PASSWORD),
```

**Why:** Model field is `password_hash`, not `hashed_password`. Without this fix, seeding raises `TypeError: 'hashed_password' is an invalid keyword argument for User`.

### Fix 2.2 — Confirm `app.core.auth.hash_password` is the canonical import

These imports were already corrected in this session:
- `backend/tests/conftest.py` — `from app.core.auth import hash_password`
- `backend/tests/unit/test_security.py` — `from app.core.auth import hash_password, verify_password`
- `backend/scripts/seed_demo.py` — `from app.core.auth import hash_password`

Verify with:

```bash
grep -rn "from app.core.security import hash_password" backend/
# Expected: zero results
```

### Fix 2.3 — Verify CORS origins match frontend port

In `backend/app/main.py`, confirm `allow_origins` includes the port Next.js runs on (default `3000`):

```python
allow_origins=["http://localhost:3000", "http://localhost:3001"]
```

---

## 3. Environment Setup

### 3.1 Spin up infra

Create / verify `docker-compose.yml` at project root contains Postgres + Redis. From repo root:

```bash
docker compose up -d postgres redis
docker compose ps   # both should be "running"
```

Wait ~5 seconds for Postgres to be ready, then verify:

```bash
docker compose exec postgres psql -U postgres -c "SELECT 1;"
```

### 3.2 Backend env file

Create `backend/.env`:

```env
ENVIRONMENT=development
POSTGRES_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/rootscope
REDIS_URL=redis://localhost:6379/0
OPENSEARCH_URL=http://localhost:9200
JWT_SECRET=dev-jwt-secret-replace-in-prod-min-32-chars
FERNET_KEY=<run: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())">
SLACK_SIGNING_SECRET=dev-slack-signing-secret-min-32-bytes
JIRA_WEBHOOK_SECRET=dev-jira-webhook-secret-min-32-bytes
OPENAI_API_KEY=                  # optional; leave empty to use Ollama
LLM_PROVIDER=ollama              # or openai / anthropic
EMBEDDING_PROVIDER=bge_m3        # local model
RERANKER_PROVIDER=bge_reranker   # local model
```

### 3.3 Frontend env file

Create `frontend/.env.local`:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

### 3.4 Run DB migrations / create tables

```bash
cd backend
python -c "
import asyncio
from app.db.postgres import engine
from app.models import Base
async def m():
    async with engine.begin() as conn:
        await conn.execute(__import__('sqlalchemy', fromlist=['text']).text('CREATE EXTENSION IF NOT EXISTS pgcrypto;'))
        await conn.execute(__import__('sqlalchemy', fromlist=['text']).text('CREATE EXTENSION IF NOT EXISTS vector;'))
        await conn.run_sync(Base.metadata.create_all)
asyncio.run(m())
"
```

### 3.5 Start backend + frontend

Two terminals:

```bash
# Terminal A
cd backend && uvicorn app.main:app --reload --port 8000
```

```bash
# Terminal B
cd frontend && npm run dev
```

Verify:

- `http://localhost:8000/health` → `{"status":"ok"}`
- `http://localhost:8000/docs` → Swagger UI loads
- `http://localhost:3000` → frontend loads

---

## 4. Seed Sample Data

After fixes from §2 applied:

```bash
cd backend
python -m scripts.seed_demo --reset
```

**Expected output:**
```
╔══════════════════════════════════════════════════╗
║         RootScope demo workspace seeded!         ║
╠══════════════════════════════════════════════════╣
║  Email:    demo@rootscope.dev                    ║
║  Password: RootScope2025!                        ║
║  Workspace: RootScope Demo                       ║
╚══════════════════════════════════════════════════╝
```

**Verify in DB:**
```bash
docker compose exec postgres psql -U postgres -d rootscope -c "
SELECT (SELECT count(*) FROM users) AS users,
       (SELECT count(*) FROM workspaces) AS workspaces,
       (SELECT count(*) FROM documents) AS documents,
       (SELECT count(*) FROM runbooks) AS runbooks,
       (SELECT count(*) FROM evaluation_runs) AS eval_runs;
"
```

Expected: `users=1, workspaces=1, documents=5, runbooks=3, eval_runs=1`.

### Extra sample data (optional richer demo)

After seed, append more data via API. Save the token from login:

```bash
TOKEN=$(curl -s -c cookies.txt -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"demo@rootscope.dev","password":"RootScope2025!"}' \
  | jq -r '.user.id')
WORKSPACE_ID=$(curl -s -b cookies.txt http://localhost:8000/api/workspaces | jq -r '.[0].id')

# Add 10 more docs
for i in 1 2 3 4 5 6 7 8 9 10; do
  curl -s -b cookies.txt -X POST http://localhost:8000/api/data-sources/docs \
    -H "X-Workspace-Id: $WORKSPACE_ID" \
    -H "Content-Type: application/json" \
    -d "{\"title\":\"Sample doc $i\",\"content\":\"Body for sample document number $i. Topic: incident handling, on-call rotation, observability stack.\",\"source_type\":\"manual\"}"
done
```

---

## 5. Automated Test Suite

**Status of test files (as of plan writing):**

| File | Phase | Tests | Status |
|------|-------|-------|--------|
| `tests/unit/test_security.py` | 1 | 14 | ✅ Written |
| `tests/unit/test_webhook_signatures.py` | 10, 17 | 7 | ✅ Written |
| `tests/unit/test_runbook_substitution.py` | 11 | 10 | ✅ Written |
| `tests/unit/test_rrf.py` | 5 | 21 | ✅ Written |
| `tests/integration/test_auth_flow.py` | 1 | 16 | ✅ Written |
| All below | 2–20 | — | ⏳ Spec'd below — to write |

### 5.1 Phase 2 — Workspaces (`tests/integration/test_workspaces.py`)

```
TestWorkspaceCRUD:
  - test_create_workspace_returns_201
  - test_create_workspace_owner_auto_added_as_member
  - test_list_workspaces_only_returns_member_workspaces
  - test_get_workspace_by_id_succeeds_for_member
  - test_get_workspace_404_for_non_member
  - test_update_workspace_name_owner_only
  - test_delete_workspace_owner_only
  - test_workspace_slug_must_be_unique

TestWorkspaceSwitching:
  - test_x_workspace_id_header_scopes_queries
  - test_x_workspace_id_header_missing_returns_400
  - test_x_workspace_id_header_not_member_returns_403
```

### 5.2 Phase 3 — Provider Configs (`tests/integration/test_providers.py`)

```
TestProviderConfig:
  - test_set_openai_api_key_encrypts_via_fernet
  - test_get_provider_config_redacts_api_key
  - test_rotate_fernet_key_old_credentials_unreadable  # security
  - test_invalid_provider_name_rejected_422
  - test_provider_changes_scoped_to_workspace
```

### 5.3 Phase 4 — Documents + Chunking (`tests/integration/test_documents.py` + `tests/unit/test_chunker.py`)

```
# Unit:
TestChunker:
  - test_short_text_yields_single_chunk
  - test_long_text_splits_with_overlap
  - test_chunk_respects_max_tokens
  - test_chunk_overlap_count_correct
  - test_empty_text_yields_no_chunks
  - test_unicode_emoji_preserved
  - test_code_block_not_split_mid_function

# Integration:
TestDocumentIngestion:
  - test_create_doc_triggers_chunking_and_embedding
  - test_doc_visible_in_search_after_ingest
  - test_duplicate_url_dedupes
  - test_large_doc_chunked_into_n_pieces
  - test_delete_doc_removes_all_chunks
```

### 5.4 Phase 5 — Search (`tests/integration/test_search.py`)

```
TestSearch:
  - test_keyword_search_returns_matching_docs
  - test_vector_search_returns_semantic_matches
  - test_hybrid_search_combines_both_via_rrf
  - test_search_results_scoped_to_workspace
  - test_search_empty_query_returns_422
  - test_search_top_k_param_respected
  - test_reranker_reorders_when_enabled
  - test_search_no_results_returns_empty_list

TestSearchSecurity:
  - test_search_blocked_for_non_member_workspace
  - test_search_does_not_leak_other_workspace_docs  # cross-tenant
```

### 5.5 Phase 6 — Conversations (`tests/integration/test_conversations.py`)

```
TestConversations:
  - test_create_conversation
  - test_list_conversations_pagination
  - test_get_messages_for_conversation
  - test_archive_conversation
  - test_delete_conversation_cascades_messages
  - test_conversation_title_auto_generated_from_first_message
  - test_conversation_scoped_to_workspace
```

### 5.6 Phase 7 — Agent / LangGraph (`tests/unit/test_agent.py`)

```
TestAgentGraph:
  - test_graph_builds_without_errors
  - test_tools_registered_workspace_scoped
  - test_search_docs_tool_filters_by_workspace
  - test_search_logs_tool_returns_vector_results
  - test_get_jira_issue_tool_404_handling
  - test_agent_handles_tool_failure_gracefully
  - test_agent_respects_max_iterations
```

### 5.7 Phase 8 — SSE Streaming (`tests/integration/test_streaming.py`)

```
TestStreaming:
  - test_stream_endpoint_returns_text_event_stream
  - test_stream_emits_token_events
  - test_stream_emits_tool_call_events
  - test_stream_emits_final_event_with_citations
  - test_stream_cancellation_releases_resources
  - test_stream_unauthenticated_returns_401
```

### 5.8 Phase 9 — Feedback + Boost (`tests/integration/test_feedback.py` + `tests/unit/test_boost.py`)

```
TestFeedback:
  - test_post_thumbs_up_increments_doc_score
  - test_post_thumbs_down_decrements_doc_score
  - test_duplicate_feedback_same_user_idempotent
  - test_feedback_boost_clamped_to_max
  - test_feedback_boost_clamped_to_min
  - test_feedback_visible_in_search_ranking
```

### 5.9 Phase 10 — Webhooks (`tests/integration/test_jira_webhook.py`)

```
TestJiraWebhook:
  - test_valid_signature_accepts_payload  # already covered for Slack in unit
  - test_invalid_signature_returns_401
  - test_replay_attack_blocked_via_nonce
  - test_issue_created_triggers_document_ingest
  - test_issue_updated_replaces_document
  - test_issue_deleted_removes_document
  - test_malformed_payload_returns_400
```

### 5.10 Phase 11 — Runbooks (`tests/integration/test_runbooks.py`)

```
TestRunbookCRUD:
  - test_create_runbook
  - test_list_runbooks_workspace_scoped
  - test_get_runbook_by_id
  - test_update_runbook
  - test_delete_runbook

TestRunbookExecution:
  - test_execute_runbook_with_params_substitutes_query
  - test_execute_missing_required_param_returns_400
  - test_execute_increments_run_count
  - test_execute_success_increments_success_count
```

### 5.11 Phase 12 — Log Streams (`tests/integration/test_log_streams.py`)

```
TestLogStreams:
  - test_create_docker_stream
  - test_test_docker_connection_endpoint
  - test_log_ingestion_parses_json_format
  - test_log_ingestion_parses_logfmt
  - test_log_ingestion_collects_stack_traces
  - test_search_logs_returns_vector_matches
  - test_log_stream_workspace_scoped
```

### 5.12 Phase 13 — Incident Timelines (`tests/integration/test_incidents.py`)

```
TestIncidentTimeline:
  - test_create_incident
  - test_add_event_to_timeline
  - test_get_timeline_chronological
  - test_timeline_includes_related_documents
  - test_incident_status_transitions
```

### 5.13 Phase 14 — Evaluations (`tests/integration/test_evaluations.py`)

```
TestEvalRuns:
  - test_create_eval_run_persists_metrics
  - test_list_eval_runs_paginated
  - test_get_eval_run_detail
  - test_metrics_recall_mrr_faithfulness_present
  - test_ci_gate_passes_when_above_threshold
  - test_ci_gate_fails_when_below_threshold
```

### 5.14 Phase 15 — Analytics (`tests/integration/test_analytics.py`)

```
TestAnalytics:
  - test_query_volume_by_day_returns_buckets
  - test_top_searches_returns_grouped_counts
  - test_avg_latency_metric_computed
  - test_feedback_distribution_metric
  - test_analytics_scoped_to_workspace
```

### 5.15 Phase 16 — Clustering (`tests/integration/test_clustering.py` + `tests/unit/test_clustering_service.py`)

```
# Unit:
TestClusteringService:
  - test_run_clustering_empty_docs_returns_zero_clusters
  - test_run_clustering_generates_labels_via_llm
  - test_hdbscan_missing_degrades_gracefully

# Integration:
TestClusterAPI:
  - test_list_clusters_returns_summary
  - test_trigger_clustering_creates_run
  - test_clusters_scoped_to_workspace
```

### 5.16 Phase 17 — Slack Bot (`tests/integration/test_slack.py`)

```
TestSlackSlashCommand:
  - test_valid_signature_accepts_command  # already covered in unit
  - test_stale_timestamp_rejected         # already covered
  - test_slash_command_returns_immediate_ack_under_3s
  - test_slash_command_posts_to_response_url_async
  - test_unknown_command_returns_help_text
```

### 5.17 Phase 18 — Invitations (`tests/integration/test_invitations.py`)

```
TestInvitations:
  - test_admin_can_create_invitation
  - test_non_admin_cannot_create_invitation_returns_403
  - test_invitation_token_is_url_safe_random
  - test_accept_invitation_valid_token_adds_member
  - test_accept_invitation_expired_token_returns_400
  - test_accept_invitation_wrong_email_returns_403
  - test_accept_invitation_already_accepted_returns_409
  - test_admin_can_remove_member
  - test_owner_cannot_remove_self
  - test_role_change_admin_only
```

### 5.18 Phase 19 — Investigations + YAML (`tests/integration/test_investigations.py`)

```
TestInvestigationSubgraph:
  - test_run_investigation_executes_all_steps
  - test_investigation_substitutes_params_per_step
  - test_investigation_returns_markdown_report
  - test_investigation_returns_dict_format
  - test_investigation_with_zero_steps_returns_empty

TestYAMLRoundTrip:
  - test_export_runbook_returns_yaml_content_disposition
  - test_export_yaml_contains_all_runbook_fields
  - test_import_yaml_creates_runbook
  - test_import_invalid_yaml_returns_400
  - test_import_missing_required_fields_returns_422
  - test_export_import_round_trip_preserves_data
```

### 5.19 Phase 20 — MCP Server (`tests/integration/test_mcp.py`)

```
TestMCPProtocol:
  - test_stdio_initialize_returns_protocol_version
  - test_stdio_list_tools_returns_known_tools
  - test_stdio_call_rootscope_search_returns_results
  - test_stdio_call_rootscope_ask_returns_answer
  - test_stdio_call_rootscope_timeline_returns_events
  - test_stdio_invalid_method_returns_jsonrpc_error
  - test_sse_endpoint_streams_events

TestMCPAuth:
  - test_mcp_requires_workspace_scoping
  - test_mcp_unauthorized_request_rejected
```

### 5.20 Security Tests (cross-cutting, `tests/security/`)

```
test_rls_enforcement.py:
  - test_user_cannot_read_other_workspace_docs
  - test_user_cannot_search_other_workspace
  - test_user_cannot_invoke_other_workspace_runbook
  - test_user_cannot_list_other_workspace_traces

test_jwt_security.py:
  - test_access_token_replay_after_logout_fails  # if denylist implemented
  - test_jwt_none_algorithm_rejected
  - test_jwt_wrong_signature_rejected
  - test_jwt_expired_rejected

test_signature_replay.py:
  - test_slack_signature_replay_within_window_blocked_by_nonce
  - test_jira_signature_replay_blocked_by_nonce

test_prompt_injection.py:
  - test_user_query_with_system_prompt_override_ignored
  - test_user_query_with_role_play_override_ignored
  - test_user_query_to_exfiltrate_other_workspace_blocked
```

### 5.21 Frontend Tests (`frontend/__tests__/`)

```
components/Sidebar.test.tsx:
  - renders all nav links
  - highlights active link based on pathname
  - workspace switcher visible

components/WorkspaceSwitcher.test.tsx:
  - lists user workspaces
  - persists selected workspace to localStorage
  - emits change event on switch

components/IncidentTimeline.test.tsx:
  - renders events in chronological order
  - shows event icons by type
  - empty state when no events

components/CodeBlock.test.tsx:
  - syntax highlighting applied to language
  - copy button copies to clipboard

components/EmptyState.test.tsx:
  - icon + title + description rendered
  - action button triggers callback

pages/runbooks/page.test.tsx:
  - create / delete / search runbook flows
  - YAML import button calls API with FormData
```

### 5.22 E2E Tests — Playwright (`frontend/e2e/`)

```
auth.spec.ts:
  - signup → login → /me → logout

chat.spec.ts:
  - send query → streamed tokens visible → citations clickable
  - thumbs-up feedback persists across reload

runbooks.spec.ts:
  - create runbook → execute with params → see result
  - export YAML → re-import → identical runbook appears

clusters.spec.ts:
  - trigger clustering → see cluster cards populated

invitations.spec.ts:
  - invite member → open invite link → accept → appears in member list
```

### 5.23 Load Tests — k6 (`load/`)

```javascript
// search-load.js
import http from 'k6/http';
export const options = { vus: 100, duration: '60s' };
export default function () {
  http.post('http://localhost:8000/api/search',
    JSON.stringify({ query: 'database connection pool', top_k: 10 }),
    { headers: { 'Content-Type': 'application/json', 'X-Workspace-Id': __ENV.WS_ID, 'Cookie': `access_token=${__ENV.TOKEN}` } }
  );
}
```

Scenarios required:
- `search-load.js` — 100 RPS for 60s, P99 < 800ms
- `stream-load.js` — 30 concurrent SSE streams for 120s
- `webhook-load.js` — 200 RPS Jira webhooks for 60s, zero 5xx
- `clustering-trigger.js` — single trigger, monitor task completion

---

## 6. Run Existing Automated Tests

```bash
cd backend
. .venv/Scripts/activate

# All tests
pytest -v

# Unit only (fast, no Docker)
pytest tests/unit/ -v

# Integration only (requires Docker)
pytest tests/integration/ -v

# With coverage
pytest --cov=app --cov-report=html --cov-report=term-missing
# open htmlcov/index.html
```

**Expected baseline** (with current files):
- `tests/unit/test_security.py` — 14 tests pass
- `tests/unit/test_webhook_signatures.py` — 7 tests pass
- `tests/unit/test_runbook_substitution.py` — 10 tests pass
- `tests/unit/test_rrf.py` — 21 tests pass
- `tests/integration/test_auth_flow.py` — 16 tests pass (requires Docker)

**Total baseline: 68 tests.**

---

## 7. Manual Smoke Test Checklist

Login at `http://localhost:3000` with `demo@rootscope.dev` / `RootScope2025!`. Then walk through every phase. Each ☐ becomes ✅ when verified.

### Phase 1 — Auth
- [ ] Signup new user works (`/auth/signup`)
- [ ] Login persists session (refresh page → still logged in)
- [ ] Logout clears session
- [ ] Protected route redirects to `/auth/login` when logged out

### Phase 2 — Workspaces
- [ ] Workspace switcher in sidebar lists "RootScope Demo"
- [ ] Can create a second workspace
- [ ] Switching workspace updates `X-Workspace-Id` and reloads dashboard
- [ ] Data from workspace A invisible in workspace B

### Phase 3 — Providers (Settings → Providers)
- [ ] Set OpenAI API key, save, refresh — key shown as `••••••••`
- [ ] Switch LLM provider to Anthropic — saved
- [ ] Provider config scoped to current workspace

### Phase 4 — Documents
- [ ] Documents page lists 5 seeded docs
- [ ] Click doc → see full content + metadata
- [ ] Add manual document via UI — appears in list within 2s
- [ ] Doc preview shows chunks

### Phase 5 — Search
- [ ] Search "database connection pool" → returns PROD-1042 + PROD-987 ranked
- [ ] Empty query disabled
- [ ] Top-k slider changes result count
- [ ] Reranker toggle changes order

### Phase 6 — Conversations
- [ ] Send query on `/chat` → conversation created in sidebar
- [ ] Switch to old conversation → messages render
- [ ] Archive conversation — hidden from default list
- [ ] Delete conversation — gone

### Phase 7 — Agent
- [ ] Ask "why is API gateway returning 503?" → answer cites PROD-1042
- [ ] Answer references runbook content from Confluence doc
- [ ] Tool calls visible in trace view

### Phase 8 — Streaming
- [ ] Tokens stream into UI character-by-character
- [ ] Stop button cancels stream mid-response
- [ ] Final message has clickable citations

### Phase 9 — Feedback
- [ ] Thumbs-up button on agent reply → toast shown
- [ ] Same query later — boosted doc ranked higher

### Phase 10 — Webhooks
- [ ] Send `POST /api/webhooks/jira` with valid HMAC sig → 200
- [ ] Same with bad sig → 401
- [ ] Issue from payload appears as Document within 5s
- [ ] Replay same payload → idempotent (no duplicate doc)

### Phase 11 — Runbooks
- [ ] `/runbooks` lists 3 seeded runbooks
- [ ] Open "Investigate service errors" → params form shown
- [ ] Execute with `service=api-gateway, error_code=503` → query runs through agent
- [ ] Run count increments
- [ ] Create new runbook → appears in list
- [ ] Delete runbook → removed

### Phase 12 — Log Streams
- [ ] `/log-streams` page loads
- [ ] Create Docker stream pointing to a running container → "test connection" succeeds
- [ ] Trigger ingest → log chunks appear in DB
- [ ] Ask agent "what errors in `<service>` last hour" → log results returned

### Phase 13 — Incident Timelines
- [ ] Open incident detail → timeline events ordered chronologically
- [ ] Add manual event → appears at correct time
- [ ] Related documents linked

### Phase 14 — Evaluations
- [ ] `/evaluations` shows 1 eval run (from seed)
- [ ] Run shows recall@1, recall@5, MRR, faithfulness
- [ ] Click run → detailed per-query breakdown

### Phase 15 — Analytics
- [ ] `/analytics` dashboard loads
- [ ] Query volume chart renders (may be sparse with fresh data)
- [ ] Top searches table populated after manual searches
- [ ] Avg latency metric reasonable (< 2s)

### Phase 16 — Recurring Issues (Clustering)
- [ ] `/clusters` page loads
- [ ] If empty → "Re-run" button visible
- [ ] Click Re-run → triggers Celery task → page refreshes with clusters
- [ ] Each cluster card has LLM-generated label + member count
- [ ] Empty state shown when no clusters

### Phase 17 — Slack
- [ ] `/settings/slack` shows endpoint URLs
- [ ] Setup steps numbered 1–6
- [ ] Env vars table shown
- [ ] Manual test: configure Slack app → `/rs why is API gateway down` → response posted in channel

### Phase 18 — Members + Invitations
- [ ] `/settings/members` lists owner
- [ ] Invite `someone@example.com` as MEMBER → pending invite row added
- [ ] Copy invite link → open in incognito → accept flow works
- [ ] After accept → new member visible in list
- [ ] Change role MEMBER → ADMIN → persisted
- [ ] Remove member → gone
- [ ] Owner cannot remove self (button disabled or error)

### Phase 19 — Investigations + YAML
- [ ] On runbook detail → "Investigate" button runs subgraph
- [ ] Report renders as Markdown with per-step sections
- [ ] "Download YAML" exports runbook file
- [ ] "Import YAML" on runbooks page accepts the downloaded file
- [ ] Imported runbook identical to original

### Phase 20 — MCP Server
- [ ] `python -m backend.mcp_server` starts stdio server (or `--sse` for HTTP)
- [ ] Send JSON-RPC `initialize` → returns protocol version
- [ ] `tools/list` → returns `rootscope_search`, `rootscope_ask`, `rootscope_timeline`
- [ ] `tools/call rootscope_search {query: "503"}` → returns hits
- [ ] Configure Claude Desktop with `mcp.json` → tools usable in Claude

---

## 8. Production Readiness Gate

A build is **production-ready** only when:

| Gate | Required |
|------|----------|
| Backend unit tests | ≥ 80% line coverage, all green |
| Backend integration tests | All green against testcontainers |
| Security test suite | All green (RLS, JWT, signatures, prompt injection) |
| Frontend unit tests | ≥ 70% coverage |
| E2E happy-path | All green in CI |
| Load test SLOs | search P99 < 800ms; stream concurrency 30+ stable; webhook 200 RPS zero 5xx |
| Manual checklist (§7) | 100% checked |
| `pip-audit` / `npm audit` | No critical / high vulnerabilities |
| Secrets scanning (`gitleaks`) | Zero leaks in repo |
| Docker image | Built reproducibly, < 500MB, runs as non-root |

CI pipeline (`.github/workflows/test.yml` — to write):

```yaml
jobs:
  lint:       ruff + mypy + eslint
  unit:       pytest tests/unit/
  integration: pytest tests/integration/ (with docker)
  security:   pytest tests/security/
  frontend:   npm test
  e2e:        npx playwright test
  load:       k6 run (nightly only)
```

---

## 9. Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `TypeError: 'hashed_password' is an invalid keyword argument` | Field name mismatch | Apply §2.1 fix |
| `ImportError: cannot import name 'hash_password' from 'app.core.security'` | Wrong module | Use `from app.core.auth import hash_password` |
| `testcontainers.core.exceptions.ContainerStartException` | Docker not running | Start Docker Desktop / daemon |
| Pytest hangs on first integration test | Postgres image pull | First run downloads `pgvector/pgvector:pg16` — wait 2–3 min |
| `OperationalError: connection refused` | Postgres not ready | `docker compose up -d postgres` then `sleep 5` |
| Frontend says "Network error" | CORS or backend down | Check `allow_origins` in `main.py` + backend running |
| `JWT_SECRET must be at least 32 characters` | Short secret | Generate `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `cryptography.fernet.InvalidToken` | FERNET_KEY changed | Re-encrypt provider credentials or wipe `provider_configs` table |
| SSE stream truncated | Reverse proxy buffering | Disable buffering: `X-Accel-Buffering: no` already set in stream_router |
| Slack signature always fails | Wrong signing secret | `SLACK_SIGNING_SECRET` env must match Slack app's Signing Secret |

---

## Appendix A — Files Already Written

```
backend/tests/
├── conftest.py                                  (fixtures, testcontainers)
├── unit/
│   ├── __init__.py
│   ├── test_security.py                         (Phase 1, 14 tests)
│   ├── test_webhook_signatures.py               (Phases 10, 17 — 7 tests)
│   ├── test_runbook_substitution.py             (Phase 11, 10 tests)
│   └── test_rrf.py                              (Phase 5, 21 tests)
├── integration/
│   ├── __init__.py
│   └── test_auth_flow.py                        (Phase 1, 16 tests)
├── security/         (empty — to populate per §5.20)
├── contract/         (empty — reserved for OpenAPI contract tests)
└── e2e/              (empty — Playwright lives in frontend/e2e)

TESTING.md            (high-level test strategy + pyramid + edge case catalog)
TESTING_PLAN.md       (this file — execution plan)
```

## Appendix B — Demo Credentials (after seed)

```
URL:       http://localhost:3000
Email:     demo@rootscope.dev
Password:  RootScope2025!
Workspace: RootScope Demo (slug: demo)
```

## Appendix C — Useful Commands

```bash
# Reset DB and re-seed
cd backend && python -m scripts.seed_demo --reset

# Wipe Redis test DB
docker compose exec redis redis-cli -n 15 FLUSHDB

# Tail backend logs
docker compose logs -f backend  # if running in compose
# or watch the uvicorn terminal

# Run a single test by name
pytest tests/unit/test_rrf.py::TestRRFBasics::test_single_list_order_preserved -v

# Run tests by marker
pytest -m "not slow"

# Verbose with print() output
pytest -v -s

# Stop on first failure
pytest -x

# Run with seed for reproducibility
pytest --hypothesis-seed=0
```

---

**End of Plan.** When Sonnet executes: start at §2 (fixes), then §3 (env), §4 (seed), §6 (existing tests), §5 (write missing tests in numerical phase order), §7 (manual), §8 (gates).
