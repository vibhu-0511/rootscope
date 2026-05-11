# RootScope — Claude Code Build Prompt (v2, 2026)

> **Instructions:** Feed this prompt to Claude Code. It will build the entire project phase by phase. After each phase, verify the output works before proceeding. If Claude Code hits context limits, paste the "Continue from Phase X" section.
>
> **Design principle:** Free-first stack with pluggable upgrade paths. Every paid component (Anthropic, OpenAI, Voyage, Cohere) has a free open-source default (Ollama, BGE-M3, BGE-reranker, etc.). User toggles paid providers by adding API keys in the UI — no code changes required.

---

## MASTER PROMPT

You are building **RootScope** — a fully usable web application that helps engineers debug issues by intelligently searching across their team's knowledge base (Jira, Confluence, GitLab) and live infrastructure (Docker logs, source code) using an AI agent.

This is NOT a toy project. End product must be:
1. A **live website** anyone can deploy and use
2. **Self-service onboarding** — users provide their API keys via the UI, no code changes needed
3. **Instantly demonstrable** — paste an error → get a root cause analysis with citations
4. **Free to run** — works fully on local Ollama + open-source models with zero paid API spend; paid keys optional for higher quality

### Project Context (Why This Exists)

At a warehouse AI/robotics startup with 12+ microservices, debugging meant:
1. Manually searching Jira for similar past tickets (~10 min)
2. Reading Confluence runbooks (~5 min)
3. Checking GitLab for recent commits that might have caused it (~10 min)
4. Tailing Docker logs across services (~5 min)
5. Finally starting to actually fix the bug

RootScope automates the entire context-gathering phase. An engineer pastes their error, and RootScope:
- Semantic-searches past tickets and docs
- Pulls recent Docker logs from affected services
- Fetches actual source code where the error occurred
- Synthesizes a root cause analysis with citations
- Suggests fixes based on similar past resolutions

---

## TECH STACK (free-first, paid-optional)

### Provider abstraction (CRITICAL)

All LLM, embedding, and reranker calls go through a `LLMProvider`, `EmbeddingProvider`, `RerankerProvider` interface. Concrete implementations selectable per-workspace via settings:

| Component | Free default (zero API cost) | Paid upgrade option |
|---|---|---|
| LLM (agent) | **Ollama** running `llama3.3:70b-instruct` or `qwen2.5:32b` locally; or **Groq** free tier (`llama-3.3-70b-versatile`) | **Anthropic Claude Sonnet 4.6 / Opus 4.7** (with prompt caching), **OpenAI GPT-5 / GPT-5-mini** |
| LLM (small tasks: titles, summaries, cluster labels) | Ollama `llama3.2:3b` or Groq `llama-3.1-8b-instant` | **Claude Haiku 4.5**, **GPT-5-mini** |
| Embeddings | **BGE-M3** (local via `FlagEmbedding` or `sentence-transformers`) — multi-lingual, dense+sparse+ColBERT in one model, 1024-dim; **OR** `nomic-embed-text-v1.5` via Ollama | **Voyage-3-large**, **OpenAI text-embedding-3-large** (Matryoshka, 3072→1024 truncation) |
| Reranker | **BGE-reranker-v2-m3** (local CPU, ~200ms for 30 docs) | **Cohere Rerank 3.5**, **Jina Reranker v2**, **Voyage Rerank-2** |
| Guardrails / prompt-injection | **Llama Prompt Guard 2** (local) + regex heuristics | **Lakera Guard**, **NeMo Guardrails** |

Provider selection precedence:
1. Workspace setting (UI dropdown: "Free local / Groq free / Anthropic / OpenAI")
2. If workspace key missing for chosen provider → fall back to next free option
3. If all paid providers down → fall back to local Ollama
4. If Ollama unreachable → return cached response or graceful error

### Backend
- **Python 3.12+**
- **FastAPI** (async REST + SSE for agent streaming; SSE preferred over WebSocket for one-way streams; WebSocket only where bidirectional is needed)
- **PostgreSQL 16 + pgvector + pgvectorscale (DiskANN)** — semantic search at scale
- **Postgres Row-Level Security (RLS)** — defense-in-depth multi-tenancy beyond app filters
- **OpenSearch 2.x** (free Apache-2.0 fork of ElasticSearch) — keyword + BM25 search, log storage at scale. Drop ElasticSearch (license complexity).
- **Redis 7** — semantic query cache + Celery broker + rate limiter
- **Celery** — async ingestion + scheduled jobs
- **LangGraph** — stateful agent orchestration (NOT plain LangChain ReAct; LangGraph is the current LangChain team's standard for cyclic, checkpointed agent flows)
- **Native tool-use** (function calling) — replaces ReAct text parsing; lower latency, lower hallucination, structured outputs
- **Pydantic v2** + **structlog** — typed schemas + structured JSON logs with correlation IDs
- **OpenTelemetry** SDK — traces + metrics + logs, exported to Tempo/Jaeger/Grafana
- **Langfuse** (self-hosted, free) — LLM-specific tracing, prompt versioning, eval scoring inline
- **RAGAS + DeepEval** — retrieval and generation eval, run as CI gate
- **Docker SDK for Python** — live log ingestion
- **httpx + tenacity** — async HTTP with retries
- **slowapi** — per-workspace rate limiting
- **argon2-cffi** — password hashing (NOT bcrypt)
- **Authlib** — OAuth (Google, GitHub) for SSO option
- **tree-sitter** — AST-aware code chunking (Feature 17)

### Frontend
- **Next.js 15** (App Router, React 19, Server Components)
- **TypeScript** (strict mode)
- **Tailwind CSS + shadcn/ui** (clean, professional UI)
- **Vercel AI SDK** (`useChat`, `streamText`, tool-call rendering) — replaces hand-rolled WebSocket chat
- **TanStack Query v5** (data fetching, formerly React Query)
- **Zustand** (client state)
- **Zod** (form validation, shared schemas)
- **openapi-typescript / orval** (codegen typed API client from FastAPI OpenAPI)
- **Recharts** (analytics)
- **shiki** (syntax highlighting; faster + VSCode themes vs react-syntax-highlighter)
- **react-virtuoso** (long message list virtualization)
- **next-themes** (dark mode)
- **sonner** (toasts), **cmdk** (command palette)
- **PostHog** (free self-host) — product analytics + session replay
- **Playwright** e2e, **Vitest** unit, **Storybook** components

### Infrastructure
- **Docker Compose** (dev + small prod): postgres, opensearch, redis, ollama, langfuse, fastapi, celery worker, celery beat, nextjs
- **Helm chart + Kustomize** (production K8s deploy)
- **Terraform** stub for AWS/GCP (optional, documented)
- **Alembic** migrations
- **Pytest + Testcontainers** (integration tests)
- **GitHub Actions** CI: lint (ruff, mypy --strict, eslint, prettier), unit, integration, RAGAS eval gate, build, push, deploy
- **pre-commit** hooks
- **Trivy / Dependabot** (dependency + container scanning)
- **Sentry** (free tier or self-host) — error tracking
- **k6** load test scripts in `/load`

### Project Structure

```
rootscope/
├── docker-compose.yml
├── docker-compose.prod.yml
├── helm/                              # Helm chart for K8s deploy
├── terraform/                         # IaC stub (AWS / GCP)
├── .github/workflows/                 # CI pipelines
├── .env.example
├── README.md
├── docs/
│   ├── adr/                           # Architecture Decision Records (10+ ADRs)
│   │   ├── 0001-pluggable-providers.md
│   │   ├── 0002-hybrid-retrieval.md
│   │   ├── 0003-langgraph-over-react.md
│   │   ├── 0004-postgres-rls.md
│   │   ├── 0005-contextual-retrieval.md
│   │   └── ...
│   └── architecture.md
│
├── backend/
│   ├── pyproject.toml
│   ├── Dockerfile                     # multi-stage, distroless, non-root
│   ├── alembic.ini
│   ├── alembic/
│   │   └── versions/
│   │       ├── 001_initial_schema.py
│   │       ├── 002_workspaces.py
│   │       ├── 003_feedback_and_traces.py
│   │       ├── 004_runbooks_and_skills.py
│   │       ├── 005_log_ingestion.py
│   │       ├── 006_evaluation.py
│   │       └── 007_rls_policies.py    # Row-Level Security
│   │
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                    # FastAPI entry point
│   │   ├── config.py                  # Pydantic settings
│   │   ├── celery_app.py
│   │   │
│   │   ├── core/
│   │   │   ├── security.py            # API key encryption (Fernet, key from KMS/Vault env)
│   │   │   ├── auth.py                # argon2id, JWT in httpOnly cookie, refresh tokens, OAuth
│   │   │   ├── rls.py                 # Postgres RLS context setter (SET LOCAL app.workspace_id)
│   │   │   ├── rate_limit.py          # slowapi config
│   │   │   ├── telemetry.py           # OpenTelemetry init
│   │   │   └── logging.py             # structlog + correlation IDs
│   │   │
│   │   ├── providers/                 # Pluggable abstractions
│   │   │   ├── llm/
│   │   │   │   ├── base.py            # LLMProvider ABC
│   │   │   │   ├── ollama.py          # Default free
│   │   │   │   ├── groq.py            # Free tier
│   │   │   │   ├── anthropic.py       # Paid, with prompt caching
│   │   │   │   ├── openai.py          # Paid
│   │   │   │   └── factory.py         # Resolve provider from workspace settings
│   │   │   ├── embedding/
│   │   │   │   ├── base.py
│   │   │   │   ├── bge_m3.py          # Default free local
│   │   │   │   ├── nomic_ollama.py    # Free via Ollama
│   │   │   │   ├── openai_embed.py    # text-embedding-3-large
│   │   │   │   ├── voyage.py
│   │   │   │   └── factory.py
│   │   │   ├── reranker/
│   │   │   │   ├── base.py
│   │   │   │   ├── bge_reranker.py    # Default free local
│   │   │   │   ├── cohere_rerank.py
│   │   │   │   ├── jina_rerank.py
│   │   │   │   └── factory.py
│   │   │   └── guardrails/
│   │   │       ├── base.py
│   │   │       ├── prompt_guard.py    # Llama Prompt Guard 2 local
│   │   │       └── lakera.py
│   │   │
│   │   ├── models/                    # SQLAlchemy 2.x async
│   │   │   ├── base.py
│   │   │   ├── workspace.py
│   │   │   ├── user.py
│   │   │   ├── data_source.py
│   │   │   ├── document.py
│   │   │   ├── sync_state.py
│   │   │   ├── conversation.py
│   │   │   ├── message.py
│   │   │   ├── query_trace.py
│   │   │   ├── feedback.py
│   │   │   ├── runbook.py
│   │   │   ├── log_stream.py
│   │   │   ├── alert.py
│   │   │   ├── eval_run.py
│   │   │   └── enums.py
│   │   │
│   │   ├── schemas/                   # Pydantic v2
│   │   │   ├── workspace.py
│   │   │   ├── user.py
│   │   │   ├── data_source.py
│   │   │   ├── query.py
│   │   │   ├── conversation.py
│   │   │   ├── feedback.py
│   │   │   ├── runbook.py
│   │   │   ├── ingest.py
│   │   │   ├── analytics.py
│   │   │   └── agent_response.py      # Structured agent output schema
│   │   │
│   │   ├── api/
│   │   │   ├── deps.py
│   │   │   ├── routes/
│   │   │   │   ├── auth_router.py
│   │   │   │   ├── oauth_router.py    # Google/GitHub SSO
│   │   │   │   ├── workspace_router.py
│   │   │   │   ├── data_source_router.py
│   │   │   │   ├── ingest_router.py
│   │   │   │   ├── query_router.py
│   │   │   │   ├── conversation_router.py
│   │   │   │   ├── feedback_router.py
│   │   │   │   ├── runbook_router.py
│   │   │   │   ├── log_stream_router.py
│   │   │   │   ├── analytics_router.py
│   │   │   │   ├── eval_router.py
│   │   │   │   ├── webhook_router.py
│   │   │   │   ├── provider_router.py # Test/select LLM/embed providers
│   │   │   │   ├── mcp_router.py      # MCP server exposing RootScope tools
│   │   │   │   └── health_router.py
│   │   │   ├── sse/
│   │   │   │   └── agent_stream.py    # SSE for one-way agent step streaming
│   │   │   └── websocket/
│   │   │       └── live_logs.py       # WebSocket only where bidirectional needed
│   │   │
│   │   ├── services/
│   │   │   ├── ingestion/
│   │   │   │   ├── fetchers/
│   │   │   │   │   ├── base_fetcher.py
│   │   │   │   │   ├── jira_fetcher.py
│   │   │   │   │   ├── confluence_fetcher.py
│   │   │   │   │   ├── gitlab_fetcher.py
│   │   │   │   │   └── docker_log_fetcher.py
│   │   │   │   ├── chunker.py             # Semantic chunking + recursive fallback
│   │   │   │   ├── code_chunker.py        # tree-sitter AST-aware chunking
│   │   │   │   ├── contextual_enricher.py # Anthropic Contextual Retrieval: prepend chunk-context
│   │   │   │   ├── embedder.py            # Batched, cached by content_hash
│   │   │   │   └── pipeline.py
│   │   │   │
│   │   │   ├── search/
│   │   │   │   ├── vector_search.py       # Dense via BGE-M3 / pgvector + DiskANN
│   │   │   │   ├── sparse_search.py       # BM25 via OpenSearch + BGE-M3 sparse vectors
│   │   │   │   ├── colbert_search.py      # BGE-M3 multi-vector late interaction (optional)
│   │   │   │   ├── cross_reference.py
│   │   │   │   ├── hybrid_search.py       # Reciprocal Rank Fusion (k=60)
│   │   │   │   ├── reranker.py            # Pluggable reranker provider
│   │   │   │   ├── query_rewriter.py      # Multi-query expansion (LLM)
│   │   │   │   ├── hyde.py                # Hypothetical Document Embeddings
│   │   │   │   └── parent_child.py        # Small-to-big retrieval
│   │   │   │
│   │   │   ├── agent/
│   │   │   │   ├── graph.py               # LangGraph StateGraph definition
│   │   │   │   ├── tools.py               # Tool definitions (native function calling)
│   │   │   │   ├── prompts.py             # Versioned in Langfuse
│   │   │   │   ├── streamer.py            # SSE step emitter
│   │   │   │   ├── code_context_tool.py
│   │   │   │   ├── citation_validator.py  # Reject ungrounded claims, retry loop
│   │   │   │   └── faithfulness_check.py  # LLM-judge gate before returning
│   │   │   │
│   │   │   ├── cache_service.py           # Semantic query cache (Redis vector)
│   │   │   ├── trace_service.py           # Langfuse + DB traces
│   │   │   ├── feedback_service.py
│   │   │   ├── runbook_service.py
│   │   │   ├── webhook_service.py         # HMAC constant-time + replay protection
│   │   │   ├── log_stream_service.py
│   │   │   ├── clustering_service.py
│   │   │   ├── timeline_service.py
│   │   │   ├── slack_service.py
│   │   │   ├── eval_service.py            # RAGAS + DeepEval
│   │   │   └── analytics_service.py
│   │   │
│   │   ├── workers/
│   │   │   ├── ingestion_worker.py
│   │   │   ├── docker_log_worker.py
│   │   │   ├── eval_worker.py
│   │   │   ├── feedback_worker.py
│   │   │   ├── clustering_worker.py
│   │   │   └── beat_schedule.py
│   │   │
│   │   ├── mcp/
│   │   │   └── server.py                  # MCP server exposing search/agent tools
│   │   │
│   │   └── db/
│   │       ├── postgres.py                # SQLAlchemy 2.x async + asyncpg
│   │       └── opensearch.py
│   │
│   ├── eval/
│   │   ├── eval_dataset.json              # 200+ stratified queries (incl. adversarial / OOD)
│   │   ├── ragas_runner.py
│   │   ├── deepeval_suite.py
│   │   └── ci_gate.py                     # Fails CI if Recall@5 regresses >2pp
│   │
│   └── tests/
│       ├── unit/
│       ├── integration/
│       └── property/                      # Hypothesis property tests
│
├── frontend/
│   ├── package.json
│   ├── tsconfig.json                      # strict
│   ├── tailwind.config.ts
│   ├── next.config.js
│   ├── playwright.config.ts
│   ├── vitest.config.ts
│   ├── .storybook/
│   │
│   ├── app/
│   │   ├── layout.tsx
│   │   ├── page.tsx
│   │   ├── login/page.tsx
│   │   ├── signup/page.tsx
│   │   ├── api/auth/[...nextauth]/route.ts
│   │   ├── (dashboard)/
│   │   │   ├── layout.tsx
│   │   │   ├── chat/page.tsx
│   │   │   ├── chat/[conversationId]/page.tsx
│   │   │   ├── settings/
│   │   │   │   ├── data-sources/page.tsx
│   │   │   │   ├── log-streams/page.tsx
│   │   │   │   ├── workspace/page.tsx
│   │   │   │   ├── providers/page.tsx     # Choose LLM/embed/rerank provider
│   │   │   │   └── api-keys/page.tsx
│   │   │   ├── runbooks/
│   │   │   │   ├── page.tsx
│   │   │   │   └── [id]/page.tsx
│   │   │   ├── analytics/page.tsx
│   │   │   └── traces/[traceId]/page.tsx
│   │   │
│   ├── components/
│   │   ├── ui/                            # shadcn/ui
│   │   ├── chat/
│   │   │   ├── ChatInput.tsx
│   │   │   ├── MessageList.tsx            # react-virtuoso
│   │   │   ├── MessageBubble.tsx
│   │   │   ├── AgentStepStream.tsx        # Vercel AI SDK + SSE
│   │   │   ├── SourceCitations.tsx
│   │   │   ├── FeedbackButtons.tsx
│   │   │   ├── FreshnessIndicator.tsx
│   │   │   ├── ConfidenceBadge.tsx        # Shows faithfulness score
│   │   │   └── IncidentTimeline.tsx
│   │   ├── data-sources/...
│   │   ├── analytics/...
│   │   └── shared/...
│   │
│   ├── lib/
│   │   ├── api.ts                         # openapi-typescript generated client
│   │   ├── sse.ts                         # SSE helper
│   │   └── auth.ts
│   │
│   └── hooks/
│       ├── useConversation.ts
│       ├── useAgentStream.ts              # Vercel AI SDK useChat wrapper
│       └── useFeedback.ts
│
└── load/
    └── k6_query.js                        # Load test scripts
```

---

## DATABASE SCHEMA

Build these Alembic migrations in order. Note `embedding_dim` is configurable per workspace; documents store dim-tagged vectors so workspaces can use different embedding models.

### 001_initial_schema.py

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS pgvectorscale;   -- DiskANN, optional but documented

-- Workspaces (multi-tenancy)
CREATE TABLE workspaces (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(100) NOT NULL,
    slug VARCHAR(100) NOT NULL UNIQUE,
    owner_email VARCHAR(255) NOT NULL,

    -- Provider selection (free defaults)
    llm_provider VARCHAR(30) NOT NULL DEFAULT 'ollama',          -- ollama|groq|anthropic|openai
    llm_model VARCHAR(100) NOT NULL DEFAULT 'llama3.3:70b-instruct',
    embedding_provider VARCHAR(30) NOT NULL DEFAULT 'bge_m3',    -- bge_m3|nomic_ollama|openai|voyage
    embedding_model VARCHAR(100) NOT NULL DEFAULT 'BAAI/bge-m3',
    embedding_dim INTEGER NOT NULL DEFAULT 1024,
    reranker_provider VARCHAR(30) NOT NULL DEFAULT 'bge_reranker',  -- bge_reranker|cohere|jina
    reranker_model VARCHAR(100) NOT NULL DEFAULT 'BAAI/bge-reranker-v2-m3',

    -- Encrypted provider API keys (optional; if null, free defaults are used)
    anthropic_api_key_encrypted TEXT,
    openai_api_key_encrypted TEXT,
    groq_api_key_encrypted TEXT,
    voyage_api_key_encrypted TEXT,
    cohere_api_key_encrypted TEXT,
    jina_api_key_encrypted TEXT,

    settings JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Users
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255),                  -- argon2id; NULL if SSO-only
    oauth_provider VARCHAR(20),                  -- google|github|null
    oauth_subject VARCHAR(255),
    name VARCHAR(255),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- User-workspace membership with roles
CREATE TABLE workspace_members (
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL DEFAULT 'MEMBER',   -- OWNER, ADMIN, MEMBER
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (workspace_id, user_id)
);

-- Data source configurations
CREATE TABLE data_sources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    source_type VARCHAR(20) NOT NULL,
    name VARCHAR(100) NOT NULL,
    config JSONB NOT NULL,
    credentials_encrypted TEXT NOT NULL,
    webhook_secret VARCHAR(64),
    is_active BOOLEAN DEFAULT TRUE,
    last_sync_at TIMESTAMPTZ,
    last_sync_status VARCHAR(20),
    error_message TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_data_sources_workspace ON data_sources(workspace_id);

-- Documents with embeddings (dim-flexible via halfvec or per-workspace partitioning)
-- Choose ONE strategy:
--   A) Single table with vector(1024) — all workspaces use same dim (simpler)
--   B) Partition by workspace_id, each workspace defines its own dim (flexible)
-- Default: strategy A with dim=1024 (BGE-M3); document strategy B in ADR-0006.
CREATE TABLE documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    data_source_id UUID NOT NULL REFERENCES data_sources(id) ON DELETE CASCADE,

    content TEXT NOT NULL,
    contextual_prefix TEXT,                   -- Anthropic Contextual Retrieval: LLM-generated chunk-context
    embedding vector(1024),                   -- BGE-M3 default
    sparse_embedding JSONB,                   -- BGE-M3 sparse (token-id -> weight)

    source_type VARCHAR(20) NOT NULL,
    source_id VARCHAR(200) NOT NULL,
    source_url TEXT,
    title VARCHAR(500),

    metadata JSONB NOT NULL DEFAULT '{}',
    content_hash VARCHAR(64) NOT NULL,

    -- Parent-child retrieval
    parent_id UUID REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INTEGER DEFAULT 0,
    total_chunks INTEGER DEFAULT 1,

    boost_score FLOAT DEFAULT 1.0,

    source_updated_at TIMESTAMPTZ,
    ingested_at TIMESTAMPTZ DEFAULT NOW(),
    embedding_model VARCHAR(100) NOT NULL
);

-- HNSW index (default) — switch to DiskANN via pgvectorscale at >5M docs
CREATE INDEX idx_documents_embedding ON documents
    USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 200);
CREATE INDEX idx_documents_workspace ON documents(workspace_id);
CREATE INDEX idx_documents_source ON documents(workspace_id, source_type);
CREATE INDEX idx_documents_source_id ON documents(workspace_id, source_id);
CREATE INDEX idx_documents_content_hash ON documents(content_hash);
CREATE INDEX idx_documents_metadata ON documents USING GIN(metadata);
CREATE INDEX idx_documents_parent ON documents(parent_id);

CREATE UNIQUE INDEX idx_documents_unique_hash ON documents(workspace_id, content_hash);

-- Sync state per source
CREATE TABLE sync_state (
    id SERIAL PRIMARY KEY,
    data_source_id UUID NOT NULL REFERENCES data_sources(id) ON DELETE CASCADE UNIQUE,
    last_synced_at TIMESTAMPTZ,
    last_sync_status VARCHAR(20),
    documents_synced INTEGER DEFAULT 0,
    last_cursor TEXT,
    error_message TEXT
);
```

### 002_workspaces.py

```sql
CREATE TABLE conversations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id),
    title VARCHAR(255),
    summary TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_conversations_user ON conversations(user_id, updated_at DESC);

CREATE TABLE messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL,
    content TEXT NOT NULL,
    sources JSONB DEFAULT '[]',
    metadata JSONB DEFAULT '{}',                  -- includes faithfulness_score, confidence
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_messages_conversation ON messages(conversation_id, created_at);
```

### 003_feedback_and_traces.py

```sql
CREATE TABLE query_traces (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    conversation_id UUID REFERENCES conversations(id) ON DELETE SET NULL,
    message_id UUID REFERENCES messages(id) ON DELETE SET NULL,
    user_id UUID REFERENCES users(id),

    query_text TEXT NOT NULL,
    final_response TEXT,

    total_latency_ms INTEGER,
    llm_tokens_input INTEGER,
    llm_tokens_output INTEGER,
    llm_tokens_cached INTEGER DEFAULT 0,           -- Anthropic prompt caching
    estimated_cost_usd DECIMAL(10,6),
    cache_hit BOOLEAN DEFAULT FALSE,

    llm_provider VARCHAR(30),
    llm_model VARCHAR(100),

    -- Faithfulness / grounding
    faithfulness_score FLOAT,
    citation_count INTEGER,

    steps JSONB NOT NULL DEFAULT '[]',
    langfuse_trace_id VARCHAR(64),                  -- Link to Langfuse

    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_traces_workspace ON query_traces(workspace_id, created_at DESC);
CREATE INDEX idx_traces_message ON query_traces(message_id);

CREATE TABLE feedback (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    message_id UUID NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id),
    rating SMALLINT NOT NULL,
    comment TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE UNIQUE INDEX idx_feedback_unique ON feedback(message_id, user_id);

CREATE TABLE document_feedback_signals (
    id SERIAL PRIMARY KEY,
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    feedback_id UUID NOT NULL REFERENCES feedback(id) ON DELETE CASCADE,
    signal FLOAT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
```

### 004_runbooks_and_skills.py

```sql
CREATE TABLE runbooks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    created_by UUID NOT NULL REFERENCES users(id),

    name VARCHAR(255) NOT NULL,
    description TEXT,
    query_template TEXT NOT NULL,
    parameters JSONB DEFAULT '[]',
    investigation_steps JSONB DEFAULT '[]',

    run_count INTEGER DEFAULT 0,
    success_count INTEGER DEFAULT 0,
    avg_helpful_rating FLOAT,

    is_public BOOLEAN DEFAULT TRUE,
    tags JSONB DEFAULT '[]',

    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_runbooks_workspace ON runbooks(workspace_id);

CREATE TABLE runbook_executions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    runbook_id UUID NOT NULL REFERENCES runbooks(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id),
    parameters JSONB NOT NULL,
    trace_id UUID REFERENCES query_traces(id),
    rating SMALLINT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
```

### 005_log_ingestion.py

```sql
CREATE TABLE log_streams (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,

    name VARCHAR(100) NOT NULL,
    container_name VARCHAR(255),
    docker_host VARCHAR(255) DEFAULT 'unix:///var/run/docker.sock',

    log_levels JSONB DEFAULT '["ERROR", "WARN"]',
    keyword_filters JSONB DEFAULT '[]',

    retention_hours INTEGER DEFAULT 168,

    is_active BOOLEAN DEFAULT TRUE,
    last_ingested_at TIMESTAMPTZ,
    error_count INTEGER DEFAULT 0,

    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_log_streams_workspace ON log_streams(workspace_id, is_active);

-- log_entries: Postgres for v1; document migration path to ClickHouse for >10M rows in ADR-0007.
CREATE TABLE log_entries (
    id BIGSERIAL PRIMARY KEY,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    log_stream_id UUID NOT NULL REFERENCES log_streams(id) ON DELETE CASCADE,

    timestamp TIMESTAMPTZ NOT NULL,
    level VARCHAR(10),
    message TEXT NOT NULL,
    raw_log TEXT,

    embedding vector(1024),

    error_type VARCHAR(100),
    stack_trace TEXT,

    created_at TIMESTAMPTZ DEFAULT NOW()
) PARTITION BY RANGE (timestamp);    -- Time-partitioned for retention/cleanup efficiency

CREATE INDEX idx_log_entries_workspace_time ON log_entries(workspace_id, timestamp DESC);
CREATE INDEX idx_log_entries_embedding ON log_entries
    USING hnsw (embedding vector_cosine_ops) WITH (m = 16);
CREATE INDEX idx_log_entries_error_type ON log_entries(error_type) WHERE error_type IS NOT NULL;
```

### 006_evaluation.py

```sql
CREATE TABLE evaluation_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,

    eval_dataset_version VARCHAR(50),
    total_queries INTEGER,

    -- Retrieval metrics
    recall_at_1 FLOAT,
    recall_at_5 FLOAT,
    recall_at_10 FLOAT,
    mrr FLOAT,
    ndcg_at_10 FLOAT,

    -- Generation metrics (RAGAS)
    context_precision FLOAT,
    context_recall FLOAT,
    faithfulness FLOAT,
    answer_relevancy FLOAT,
    answer_correctness FLOAT,

    -- Configuration tested
    chunk_size INTEGER,
    chunking_strategy VARCHAR(50),                  -- recursive|semantic|contextual
    embedding_provider VARCHAR(30),
    embedding_model VARCHAR(100),
    use_reranker BOOLEAN,
    reranker_model VARCHAR(100),
    use_hyde BOOLEAN,
    use_query_rewriting BOOLEAN,
    use_contextual_retrieval BOOLEAN,

    detailed_results JSONB,

    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_eval_runs_workspace ON evaluation_runs(workspace_id, created_at DESC);

CREATE TABLE issue_clusters (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,

    cluster_label VARCHAR(255),
    representative_doc_id UUID REFERENCES documents(id),
    member_count INTEGER,
    avg_similarity FLOAT,

    last_updated TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE issue_cluster_members (
    cluster_id UUID NOT NULL REFERENCES issue_clusters(id) ON DELETE CASCADE,
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    similarity_to_centroid FLOAT,
    PRIMARY KEY (cluster_id, document_id)
);
```

### 007_rls_policies.py

```sql
-- Enable Row-Level Security on every workspace-scoped table
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE query_traces ENABLE ROW LEVEL SECURITY;
ALTER TABLE feedback ENABLE ROW LEVEL SECURITY;
ALTER TABLE runbooks ENABLE ROW LEVEL SECURITY;
ALTER TABLE log_streams ENABLE ROW LEVEL SECURITY;
ALTER TABLE log_entries ENABLE ROW LEVEL SECURITY;
ALTER TABLE evaluation_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE issue_clusters ENABLE ROW LEVEL SECURITY;
ALTER TABLE data_sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE sync_state ENABLE ROW LEVEL SECURITY;

-- Policy uses session-local GUC set per request: SET LOCAL app.workspace_id = '...'
CREATE POLICY workspace_isolation ON documents
    USING (workspace_id::text = current_setting('app.workspace_id', true));

-- Repeat policy for every workspace-scoped table.
-- A dedicated DB role (e.g., rootscope_app) runs without BYPASSRLS so policies always apply.
```

---

## ALL 17 FEATURE SPECIFICATIONS

### Feature 1: Feedback Loop (👍/👎 on Responses)

**Frontend:**
- After every assistant message, show 👍 / 👎 buttons + optional "Add comment" link
- Clicking 👍 or 👎 sends `POST /api/feedback` with `{messageId, rating, comment?}`
- Visual confirmation: "Thanks for your feedback"

**Backend:**
- `feedback_service.py` records rating
- For 👍: each cited document `boost_score += 0.05` (capped at 2.0)
- For 👎: each cited document `boost_score -= 0.03` (floored at 0.5)
- Feedback signals stored in `document_feedback_signals` for audit
- Vector search uses: `final_score = (1 - cosine_distance) * boost_score`
- 👎 with comment → enqueued to active-learning review queue (becomes eval set candidate)

### Feature 2: Semantic Query Caching

**How it works:**
- Before running agent, check Redis cache:
  1. Compute query embedding via configured embedding provider
  2. Look up recent cached queries in workspace (last 10 minutes) using Redis vector similarity (RediSearch FT.SEARCH with KNN, or sorted-set + cosine fallback)
  3. If any have cosine similarity > 0.95 → return cached response
  4. Otherwise, run agent and cache result

**Implementation:**
- Redis key pattern: `cache:{workspace_id}:{query_hash}`
- Stored: `{query_text, query_embedding, response, sources, cached_at, faithfulness_score}`
- TTL: 10 minutes
- Maintain a Redis sorted set / RediSearch index of recent query embeddings
- Cache invalidation: when document is updated, invalidate cached queries that referenced it (via inverted index `cache_doc:{doc_id} -> [cache_keys]`)

**Result:** Repeat / near-duplicate queries return in <200ms instead of 8-15s, saving LLM costs.

### Feature 3: Agent Trace Logging (Full Observability)

**What's logged:**
For every query, store in `query_traces` AND emit to **Langfuse** (free self-hosted) AND OpenTelemetry spans:
```json
{
  "query": "scan failure inventory mismatch",
  "llm_provider": "anthropic",
  "llm_model": "claude-sonnet-4-6",
  "llm_tokens_cached": 3200,
  "steps": [
    {
      "step_number": 1,
      "type": "thought",
      "content": "I should search for similar past issues first",
      "duration_ms": 0
    },
    {
      "step_number": 2,
      "type": "tool_call",
      "tool": "vector_search",
      "input": {"query": "scan failure", "top_k": 10},
      "output": [{"id": "...", "title": "SCAN-892", "similarity": 0.89}],
      "duration_ms": 47
    }
  ],
  "total_latency_ms": 8543,
  "estimated_cost_usd": 0.0067,
  "faithfulness_score": 0.92,
  "citation_count": 4
}
```

**Frontend:**
- `traces/[traceId]/page.tsx` shows step-by-step expandable view
- Each step shows: thought / tool_call / observation, inputs, outputs, latency, token cost
- Link to Langfuse for cross-trace analysis
- Useful for debugging the debugger

### Feature 4: Webhook-Based Real-Time Ingestion

**Setup flow (UI):**
1. User configures Jira data source
2. RootScope generates unique webhook URL: `https://rootscope.io/api/webhooks/{data_source_id}?secret=xxx`
3. User pastes into Jira webhook config
4. RootScope verifies HMAC on incoming webhooks

**On webhook receipt:**
- `webhook_router.py` receives event
- **Constant-time HMAC compare** (`hmac.compare_digest`)
- **Replay protection**: reject if `X-Timestamp` > 5 min old; nonce stored in Redis with TTL
- Enqueues Celery task to fetch + ingest changed item
- Returns 200 immediately (don't block Jira)

**Webhook events handled:**
- Jira: `jira:issue_created`, `jira:issue_updated`, `comment_created`
- GitLab: `push`, `merge_request`, `note`
- Confluence: `page_created`, `page_updated`

**Fallback:** If webhooks not set up, scheduled polling runs every 15 minutes via Celery Beat.

### Feature 5: Multi-Turn Conversation

**Frontend:**
- Chat interface uses **Vercel AI SDK** `useChat` for streaming + history
- Sidebar shows past conversations (titled by first message)
- New conversations created via "New Chat" button or after >2 hours of inactivity

**Backend:**
- Each user message → row in `messages`
- Agent sees last N messages (default 10)
- Long conversations: regenerate summary every 20 messages, replace older messages with summary
- Title auto-generated from first user message via small/cheap LLM (e.g., Llama 3.2 3B locally, or Haiku 4.5 if paid)

**Context window management:**
```python
def build_agent_context(conversation_id, current_message):
    # Get summary of older messages (if exists)
    # Get last 10 messages
    # Combine: [summary] + [last 10 messages] + [current message]
    # If total tokens > model context limit: drop older, regenerate summary
    # If using Anthropic: mark static system prompt + retrieved docs with cache_control
```

### Feature 6: Retrieval Evaluation Dashboard

**Pre-built evaluation set:**
- `eval/eval_dataset.json` contains **200+ stratified queries**:
  - 60% in-domain (tickets/docs/code that exist in seed data)
  - 20% multi-hop (require cross-source reasoning)
  - 10% adversarial (prompt injection attempts, ambiguous queries)
  - 10% out-of-domain (correct answer = "insufficient context")
- Each entry: `{query, expected_doc_ids, expected_keywords, expected_refusal, difficulty}`

**Evaluation pipeline (`eval_worker.py`):**
- Runs every Sunday night via Celery Beat AND on every PR via GitHub Actions
- Uses **RAGAS** (context_precision, context_recall, faithfulness, answer_relevancy, answer_correctness) + **DeepEval** custom metrics
- Computes Recall@{1,5,10}, MRR, nDCG@10
- LLM-as-judge with G-Eval rubric for faithfulness
- Stores in `evaluation_runs`
- **CI gate**: PR fails if Recall@5 regresses >2pp or faithfulness drops >5pp vs main

**Frontend (`/analytics`):**
- Trend lines: Recall@5, MRR, faithfulness over last 12 weeks
- Comparison: providers (Ollama vs Anthropic vs OpenAI), with/without reranker, with/without HyDE
- Per-query breakdown table with diff vs prior run

### Feature 7: Incident Timeline Reconstruction

**Tool added to agent:**
- `build_timeline(jira_key)`: Given Jira ticket, returns chronological events

**Implementation:**
1. Fetch Jira ticket creation date + all comments (with timestamps)
2. Find related GitLab commits (mentioned in commits / MR descriptions)
3. Find related Confluence pages (referenced or linking ticket)
4. Find related log entries (containing ticket key or error messages from ticket)
5. Sort all events chronologically
6. Return as structured timeline

**Frontend:**
- `IncidentTimeline.tsx` renders vertical timeline
- Each event: timestamp, source icon (Jira/GitLab/Confluence/Logs), event type, summary
- Color-coded: blue (creation/comment), green (commit/fix), red (related error logs)
- Click event → opens source in new tab

### Feature 8: Source Freshness Indicators

**Per source:**
- Track `last_synced_at` and `last_sync_status` per `data_source_id`
- `freshness_age = NOW() - last_synced_at`

**Frontend display:**
- Green dot + "Synced 2 min ago" → Healthy
- Yellow dot + "Synced 1 hour ago" → Warning
- Red dot + "⚠️ Last sync: 2 days ago — data may be stale" → Stale

**On every search result:**
- Display "Synced X ago" badge per source
- If a source is stale, show banner at top of search results

**Configurable thresholds (per workspace):**
- `fresh_threshold_minutes`: 30
- `stale_threshold_minutes`: 1440

### Feature 9: Saved Runbooks (Investigation Playbooks)

**Creating a runbook:**
- After successful debugging session, click "Save as Runbook"
- Modal asks: name, description, parameters
- Example: query "scan service timing out for customer XYZ" becomes runbook:
  - Name: "Diagnose service timeout"
  - Template: "{service_name} timing out for customer {customer_name}"
  - Parameters: `service_name`, `customer_name`

**Running a runbook:**
- `/runbooks` lists all (own + workspace)
- Click → fill parameters → "Run"
- Backend substitutes parameters into template → runs agent
- Result shown in fresh conversation, marked "From runbook: [name]"

**Stats:**
- Each runbook tracks: `run_count`, `avg_helpful_rating`
- Highly-rated runbooks appear at the top

### Feature 10: Cross-Encoder Reranking + Modern Retrieval

**Three-stage retrieval:**
1. **Recall stage (fast):** Hybrid search (BGE-M3 dense + BM25 sparse via OpenSearch + BGE-M3 lexical sparse vectors) with **Reciprocal Rank Fusion (k=60)** → top 50 candidates
2. **Optional ColBERT late-interaction stage:** BGE-M3 multi-vector scoring on top 50 → top 30
3. **Precision stage:** Cross-encoder reranker (BGE-reranker-v2-m3 default, Cohere/Jina if configured) → top 10

**Query-side enhancements (toggle per workspace):**
- **HyDE**: small LLM drafts hypothetical answer, embed that, search
- **Multi-query rewriting**: LLM expands query to 3-5 variants, fuse results via RRF
- **Contextual Retrieval** (Anthropic): chunks pre-enriched with LLM-generated context at ingestion time
- **Parent-child**: embed small chunks (256 tok), retrieve, return parent (1024-2048 tok) to LLM

**Performance:**
- Recall stage: ~50ms
- Cross-encoder rerank top 30: ~200ms (CPU, BGE-reranker-v2-m3)
- Quality improvement: +15-25% Recall@5 vs vector-only baseline (verified by RAGAS)

**Toggles:** `workspace.settings.{use_reranker, use_hyde, use_query_rewriting, use_contextual_retrieval, use_colbert}` — all visible in eval dashboard for A/B comparison.

### Feature 11: Slack Bot Interface

**Setup:**
- User installs RootScope Slack app
- App receives slash commands: `/rootscope <query>`

**Behavior:**
- `/rootscope why is the scan pipeline failing?`
- Bot responds in-thread with agent's answer + clickable source citations
- Buttons: "Save as runbook" / "Open in RootScope" / "👍 Helpful" / "👎 Not helpful"

**Implementation:**
- `slack_service.py` registers slash command handler with **signature verification**
- On command: enqueue agent execution → post initial "🤔 Investigating..." → update message with final response (Block Kit)
- Streaming option: edit message as agent makes progress (every 2s)

### Feature 12: Similar Issues Clustering

**Background job (`clustering_service.py`):**
- Runs nightly via Celery Beat
- For all Jira tickets in workspace, run **HDBSCAN** (better than DBSCAN for variable density) on embeddings
- Group tickets with cosine similarity > 0.85
- LLM generates cluster label: "Scan timeout issues with concurrent batches"
- Store in `issue_clusters` and `issue_cluster_members`

**Frontend:**
- `/analytics` → "Recurring Issues" section
- Shows top 10 clusters by member count
- Each cluster: label, count, "View tickets" link
- Click → list of all tickets

**Use case:** Identifies systemic issues. "We've had 7 similar timeout issues in 3 months — needs an architectural fix."

### Feature 13: Skills/Runbooks System (Advanced)

**Beyond simple runbooks (Feature 9), structured investigation playbooks:**

**Skill definition:**
```yaml
name: "Diagnose deployment failure"
description: "Investigates why a deployment failed by checking logs, recent commits, and known issues"
parameters:
  - name: service_name
    type: string
  - name: deployment_time
    type: datetime
investigation_steps:
  - tool: search_logs
    args:
      service: "{service_name}"
      time_range: "{deployment_time} - 1h to {deployment_time} + 1h"
      level: ERROR
  - tool: vector_search
    args:
      query: "{service_name} deployment failure"
  - tool: cross_reference
    args:
      use_results_from: "step_1"
synthesis_prompt: "Based on the logs and similar past issues, identify root cause for {service_name}."
```

**Behavior:**
- More structured than free-form runbooks
- Pre-defined tool call sequence
- LLM does final synthesis but follows playbook
- Reusable, shareable, version-controlled (export as YAML)

### Feature 14: Real-Time Agent Streaming via SSE

**SSE endpoint:** `GET /api/agent/stream/{conversation_id}` (SSE chosen over WebSocket; one-way, simpler reverse-proxying, native browser EventSource)

**Streaming flow:**
1. Frontend opens SSE on chat page (via Vercel AI SDK `useChat`)
2. User sends message → frontend posts to `/api/query` → response stream multiplexes via SSE
3. As agent runs, each step is published:
   ```json
   {"type": "step", "step": 1, "kind": "thought", "content": "Searching for similar issues..."}
   {"type": "step", "step": 2, "kind": "tool_call", "tool": "vector_search", "input": {...}}
   {"type": "step", "step": 2, "kind": "observation", "result": "Found 3 results"}
   {"type": "token", "delta": "Based on..."}
   {"type": "complete", "message_id": "...", "final_response": "...", "faithfulness_score": 0.92}
   ```
4. Frontend renders steps in `AgentStepStream.tsx` (collapsible, like Claude's thinking display)

**User experience:**
- Instead of staring at spinner for 12 seconds, user sees agent reasoning unfold in real-time
- Builds trust + reduces perceived latency

### Feature 15: Multi-Workspace Isolation

**Implementation (defense in depth):**
1. **App layer:** every query filters by `workspace_id`
2. **DB layer:** Postgres RLS policies (migration 007) — even a buggy query can't cross tenants
3. **OpenSearch:** each workspace has its own index `rootscope-{workspace_slug}` with index-level access via API key
4. **Redis:** all keys prefixed with workspace ID
5. **Automated test:** integration test creates 2 workspaces, attempts cross-tenant access via every endpoint and direct SQL — must fail

**UI:**
- Workspace switcher top-left (Slack-style)
- Settings → Workspace: invite members, change role, delete
- Each user can be in multiple workspaces

**Security:**
- API endpoints check workspace access via `Depends(require_workspace_member)`
- Owner: invite/remove members, change settings, delete workspace
- Admin: configure data sources, view all conversations
- Member: query, save runbooks, give feedback

### Feature 16: Live Docker Log Ingestion

**Setup (UI):**
1. Settings → Log Streams
2. Add: container name, log levels (ERROR, WARN), retention period
3. Docker log worker tails container's logs

**Worker (`docker_log_worker.py`):**
- Celery worker with Docker socket access
- For each active log stream:
  1. Connects via Docker SDK: `client.containers.get("scan-service").logs(stream=True, follow=True)`
  2. Parses each line: timestamp, level, message
  3. Filters by configured log levels
  4. Detects errors: regex for `Exception:`, `ERROR:`, stack-trace patterns
  5. For errors, embeds (configured embedding provider) and stores in `log_entries`
  6. For non-errors, stores raw text without embedding (cheaper)

**Search integration:**
- Tool added to agent: `search_logs(service?, time_range?, query?)`
- Returns recent log entries matching criteria
- Agent correlates: "I see SCAN-892 was about NullPointerException in InventoryCounter. Checking logs..." → calls `search_logs` → finds matching errors from last hour

**Cleanup:**
- Daily Celery Beat job drops time-partitioned chunks older than `retention_hours` (efficient via partition DROP, no DELETE scan)

### Feature 17: Code Repository Awareness

**New agent tool:** `get_code_context(file_path, line_number?, function_name?, repo?)`

**Implementation:**
- When agent encounters `NullPointerException at ScanService.java:142`:
  1. Parse: file = "ScanService.java", line = 142
  2. Use GitLab API to fetch file content from default branch
  3. Extract surrounding context (line ± 10 lines) **using tree-sitter** to expand to full enclosing function
  4. Get last commit that modified this file (and the line, via `git blame` API)
  5. Return: `{file_path, line_number, code_snippet, enclosing_function, last_modified_by, last_modified_commit, last_modified_date}`

**Caching:**
- Cache code snippets in Redis: `code:{repo}:{file_path}:{commit_sha}`
- Invalidate when GitLab webhook reports push to file

**Agent behavior:**
- After getting code context: "The error is at ScanService.java:142, in `validateScan()`. Here's the code: ```java [snippet]```. Last modified in commit abc123 by Jane Doe. The null check is missing on line 142."

**Frontend:**
- Code snippets render with **shiki** syntax highlighting
- Click to open in GitLab

---

## ENVIRONMENT VARIABLES (.env.example)

```bash
# ──────────────── Database ────────────────
POSTGRES_URL=postgresql+asyncpg://rootscope:rootscope@postgres:5432/rootscope
OPENSEARCH_URL=http://opensearch:9200
OPENSEARCH_USER=admin
OPENSEARCH_PASSWORD=admin

# ──────────────── Redis ────────────────
REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/1
CELERY_RESULT_BACKEND=redis://redis:6379/2

# ──────────────── Encryption (rotate via KMS / Vault in prod) ────────────────
FERNET_KEY=<generate: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())">

# ──────────────── Auth ────────────────
JWT_SECRET=<random-64-char>
JWT_EXPIRY_MINUTES=10080
JWT_REFRESH_EXPIRY_DAYS=30
COOKIE_SECURE=true
COOKIE_SAMESITE=lax

# OAuth (optional)
GOOGLE_OAUTH_CLIENT_ID=
GOOGLE_OAUTH_CLIENT_SECRET=
GITHUB_OAUTH_CLIENT_ID=
GITHUB_OAUTH_CLIENT_SECRET=

# ──────────────── Free LLM defaults ────────────────
OLLAMA_BASE_URL=http://ollama:11434
OLLAMA_LLM_MODEL=llama3.3:70b-instruct          # or qwen2.5:32b for smaller hardware
OLLAMA_SMALL_MODEL=llama3.2:3b
OLLAMA_EMBEDDING_MODEL=nomic-embed-text:v1.5    # alternative to BGE-M3

# Free hosted (no key needed for free tier)
GROQ_API_KEY=                                    # Optional; free tier 30 req/min

# ──────────────── Paid providers (all optional) ────────────────
ANTHROPIC_API_KEY=                               # Claude Sonnet 4.6 / Opus 4.7 / Haiku 4.5
OPENAI_API_KEY=                                  # GPT-5 / embeddings
VOYAGE_API_KEY=                                  # voyage-3-large embeddings
COHERE_API_KEY=                                  # Cohere Rerank 3.5
JINA_API_KEY=                                    # Jina Reranker v2

# ──────────────── Local embedding/reranker models (downloaded on first run) ────────────────
BGE_M3_MODEL=BAAI/bge-m3
BGE_RERANKER_MODEL=BAAI/bge-reranker-v2-m3

# ──────────────── Provider defaults (workspace can override) ────────────────
DEFAULT_LLM_PROVIDER=ollama                      # ollama|groq|anthropic|openai
DEFAULT_EMBEDDING_PROVIDER=bge_m3                # bge_m3|nomic_ollama|openai|voyage
DEFAULT_RERANKER_PROVIDER=bge_reranker           # bge_reranker|cohere|jina
DEFAULT_EMBEDDING_DIM=1024

# ──────────────── Frontend ────────────────
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_SSE_URL=http://localhost:8000

# ──────────────── Docker socket (log ingestion) ────────────────
DOCKER_HOST=unix:///var/run/docker.sock

# ──────────────── Slack (optional) ────────────────
SLACK_SIGNING_SECRET=
SLACK_BOT_TOKEN=

# ──────────────── Observability ────────────────
LANGFUSE_HOST=http://langfuse:3000
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
OTEL_EXPORTER_OTLP_ENDPOINT=http://tempo:4317
SENTRY_DSN=
POSTHOG_API_KEY=
POSTHOG_HOST=http://posthog:8000

# ──────────────── Rate limiting ────────────────
RATE_LIMIT_QUERIES_PER_HOUR=100
```

---

## DOCKER COMPOSE

```yaml
version: '3.8'

services:
  postgres:
    image: pgvector/pgvector:pg16
    environment:
      POSTGRES_DB: rootscope
      POSTGRES_USER: rootscope
      POSTGRES_PASSWORD: rootscope
    ports: ["5432:5432"]
    volumes: [pgdata:/var/lib/postgresql/data]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U rootscope"]
      interval: 5s
      timeout: 5s
      retries: 5

  opensearch:
    image: opensearchproject/opensearch:2.13.0
    environment:
      - discovery.type=single-node
      - DISABLE_SECURITY_PLUGIN=true
      - "OPENSEARCH_JAVA_OPTS=-Xms512m -Xmx512m"
    ports: ["9200:9200"]
    volumes: [osdata:/usr/share/opensearch/data]

  redis:
    image: redis/redis-stack:7.4.0-v0      # includes RediSearch for vector cache
    ports: ["6379:6379"]
    volumes: [redisdata:/data]

  ollama:
    image: ollama/ollama:latest
    ports: ["11434:11434"]
    volumes: [ollamadata:/root/.ollama]
    # Pull models on first boot:
    # docker exec ollama ollama pull llama3.3:70b-instruct
    # docker exec ollama ollama pull llama3.2:3b
    # docker exec ollama ollama pull nomic-embed-text:v1.5

  langfuse:
    image: langfuse/langfuse:latest
    depends_on: [postgres]
    ports: ["3001:3000"]
    environment:
      DATABASE_URL: postgresql://rootscope:rootscope@postgres:5432/langfuse
      NEXTAUTH_SECRET: ${JWT_SECRET}
      NEXTAUTH_URL: http://localhost:3001
      SALT: ${FERNET_KEY}

  backend:
    build:
      context: ./backend
      dockerfile: Dockerfile
    ports: ["8000:8000"]
    env_file: [.env]
    depends_on:
      postgres: {condition: service_healthy}
      opensearch: {condition: service_started}
      redis: {condition: service_started}
      ollama: {condition: service_started}
    volumes:
      - ./backend:/app
      - /var/run/docker.sock:/var/run/docker.sock
      - hf_cache:/root/.cache/huggingface       # BGE-M3 / reranker model cache

  celery_worker:
    build:
      context: ./backend
      dockerfile: Dockerfile
    command: celery -A app.celery_app worker -l info -Q default,ingestion,docker_logs,eval
    env_file: [.env]
    depends_on: [redis, postgres, ollama]
    volumes:
      - ./backend:/app
      - /var/run/docker.sock:/var/run/docker.sock
      - hf_cache:/root/.cache/huggingface

  celery_beat:
    build:
      context: ./backend
      dockerfile: Dockerfile
    command: celery -A app.celery_app beat -l info
    env_file: [.env]
    depends_on: [redis]
    volumes: [./backend:/app]

  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile
    ports: ["3000:3000"]
    env_file: [.env]
    depends_on: [backend]

volumes:
  pgdata:
  osdata:
  redisdata:
  ollamadata:
  hf_cache:
```

`docker-compose.prod.yml` overlays adds: Tempo (OTEL traces), Grafana (dashboards), Sentry, NGINX with TLS, autoscaling for celery_worker.

---

## IMPLEMENTATION INSTRUCTIONS

### Build Order (Phases)

**Phase 0: Provider Abstraction & ADRs**
1. Write ADRs 0001-0010 in `docs/adr/`
2. Implement `providers/llm/`, `providers/embedding/`, `providers/reranker/` ABCs + factories
3. Implement Ollama, BGE-M3, BGE-reranker concrete classes (free defaults)
4. Implement Anthropic, OpenAI, Voyage, Cohere, Jina classes (paid options)
5. Each provider has `health_check()` method
6. Provider factory falls back gracefully (paid → free → cached)
7. **Verify:** unit tests pass for all providers when keys present; free defaults always work

**Phase 1: Foundation + Database + Auth**
1. Create root project structure
2. Backend: FastAPI skeleton, Alembic configured, OpenTelemetry init, structlog
3. Frontend: Next.js 15 with App Router, Tailwind, shadcn/ui
4. Create migrations 001-007 (including RLS policies)
5. SQLAlchemy 2.x async models
6. **argon2id** password hashing, JWT in **httpOnly + Secure + SameSite cookie**, refresh token rotation
7. OAuth (Google + GitHub) via Authlib (optional)
8. Workspace creation + member management
9. RLS context middleware (`SET LOCAL app.workspace_id` per request)
10. **Verify:** Sign up, log in (password + OAuth), create workspace, see empty dashboard. Cross-tenant query attempts blocked at DB layer.

**Phase 2: Data Source Configuration UI**
1. "Settings → Data Sources" page
2. Forms for Jira / Confluence / GitLab (URL + token + project/space key)
3. Encrypt credentials with Fernet before storing
4. "Test Connection" button validates via test API call
5. Generate webhook URL after creation
6. "Settings → API Keys" for paid provider keys (Anthropic, OpenAI, Voyage, Cohere, etc.) — all optional
7. "Settings → Providers" for choosing LLM / embedding / reranker per workspace
8. **Verify:** All 3 data sources configurable via UI; test passes; provider switch persists.

**Phase 3: Ingestion Pipeline**
1. Fetchers for Jira / Confluence / GitLab (httpx + tenacity exponential backoff)
2. Chunker: semantic chunking (LangChain `SemanticChunker`) with recursive fallback
3. Code chunker: tree-sitter AST-aware
4. **Contextual enricher**: small LLM prepends chunk-context per Anthropic Contextual Retrieval (cached by content_hash, ~$1.02/M-tokens with prompt caching)
5. Embedder: batched calls via configured embedding provider, cached by `content_hash`
6. Pipeline orchestrator (asyncio.gather)
7. Wire to Celery
8. Ingestion status UI
9. **Verify:** "Sync now" → fetch → chunk → enrich → embed → store → status updates real-time.

**Phase 4: Hybrid Search**
1. Vector search (pgvector cosine, ef_search tuned)
2. Sparse search (OpenSearch BM25 + BGE-M3 sparse vectors)
3. Optional ColBERT late-interaction (BGE-M3 multi-vector)
4. Cross-reference search
5. Hybrid via Reciprocal Rank Fusion (k=60)
6. Pluggable reranker via provider factory
7. Query rewriter (multi-query)
8. HyDE
9. Parent-child retrieval
10. Minimal `/api/search` endpoint
11. **Verify:** Search returns relevant results; RAGAS context_precision >0.7 on seed eval set.

**Phase 5: LangGraph Agent**
1. **LangGraph StateGraph** (NOT plain ReAct text-parsing)
2. Native tool-use (function calling) via configured LLM provider
3. Tools: vector_search, keyword_search, cross_reference, search_logs, get_code_context, build_timeline
4. Structured output schema (Pydantic) for final response with citations
5. Citation validator: rejects ungrounded claims, retries up to 2x
6. Faithfulness check (LLM-judge) before returning
7. `POST /api/query`
8. Basic chat UI (Vercel AI SDK)
9. **Verify:** User asks question → gets agent response with citations; faithfulness >0.85.

**Phase 6: Multi-Turn Conversation**
1. Conversations + messages tables + APIs
2. Agent accepts conversation history as state
3. Conversation list sidebar
4. Auto-generate titles from first message (small LLM)
5. Context window management (summarize after 20 messages)
6. Anthropic prompt caching: mark static system prompt + retrieved docs with `cache_control` (90% cost discount on cache hits)
7. **Verify:** Multi-turn works; switch between past chats; cache_control reduces tokens visible in trace.

**Phase 7: Real-Time Agent Streaming via SSE (Feature 14)**
1. SSE endpoint `/api/agent/stream/{conversation_id}`
2. Agent emits step events to SSE channel (Redis pub-sub fanout)
3. `AgentStepStream.tsx` via Vercel AI SDK
4. Display Think → Tool → Observation → Token in real-time, collapsible
5. **Verify:** User sees agent's reasoning unfold live, tokens stream as generated.

**Phase 8: Feedback Loop + Trace Logging (Features 1, 3)**
1. Feedback endpoint + 👍/👎 UI
2. Wire feedback → update `boost_score`
3. Query trace logging (DB + Langfuse + OTEL)
4. Trace viewer page `/traces/[traceId]`
5. **Verify:** 👍 → boost increases. Open trace → all steps + token counts + faithfulness shown. Trace also visible in Langfuse UI.

**Phase 9: Semantic Caching (Feature 2)**
1. Redis-based semantic cache via RediSearch vector index
2. Cache hit/miss metric in traces
3. Inverted index for invalidation: `cache_doc:{doc_id} → [cache_keys]`
4. **Verify:** Repeat similar query → returns <200ms with `cache_hit: true`; cost dashboard reflects savings.

**Phase 10: Webhook Ingestion (Feature 4)**
1. Webhook endpoint `/api/webhooks/{data_source_id}`
2. **Constant-time HMAC verify** + replay protection (timestamp + Redis-backed nonce)
3. Enqueue Celery task per event
4. Show webhook URL in data source UI
5. **Verify:** Trigger Jira webhook → indexed within 30s. Replay attack blocked.

**Phase 11: Source Freshness + Saved Runbooks (Features 8, 9)**
1. Freshness indicators in UI
2. Runbook CRUD + UI
3. "Save as Runbook" after debugging session
4. Runbook list with stats
5. Parameter substitution
6. **Verify:** Save query as runbook → run later with different params.

**Phase 12: Live Docker Log Ingestion (Feature 16)**
1. log_streams CRUD + UI
2. docker_log_worker (Docker SDK, tail mode)
3. Parse logs (timestamp, level, error type, stack trace)
4. Embed errors via configured embedding provider; store in time-partitioned `log_entries`
5. `search_logs` agent tool
6. Daily partition-DROP cleanup
7. **Verify:** Configure log stream → trigger error → query → agent finds error.

**Phase 13: Code Repository Awareness (Feature 17)**
1. `get_code_context` tool
2. GitLab API: file content at line + git blame
3. tree-sitter to expand to enclosing function
4. Cache snippets in Redis
5. Frontend: shiki syntax highlighting
6. **Verify:** Stack trace → fetches actual code → quotes relevant lines.

**Phase 14: Incident Timeline (Feature 7)**
1. `build_timeline` tool
2. Aggregate Jira + GitLab + Confluence + logs
3. Sort chronologically, classify event types
4. `IncidentTimeline.tsx` visual component
5. **Verify:** Query about Jira ticket → returns visual timeline.

**Phase 15: Evaluation Dashboard (Feature 6)**
1. `eval/eval_dataset.json` with 200+ stratified queries (incl. adversarial + OOD)
2. RAGAS + DeepEval runner
3. Schedule weekly via Celery Beat
4. **GitHub Actions CI gate**: PR fails if Recall@5 regresses >2pp
5. `/analytics` dashboard with trend charts + provider comparison
6. **Verify:** Manual eval run populates metrics; CI blocks regression PR.

**Phase 16: Issue Clustering (Feature 12)**
1. HDBSCAN on Jira embeddings
2. Schedule nightly via Celery Beat
3. LLM cluster labels
4. "Recurring Issues" section
5. **Verify:** Click cluster → see related tickets.

**Phase 17: Slack Bot (Feature 11)**
1. Slack app + slash command + signing secret verification
2. Slash command handler
3. Initial "Investigating..." → updated final response
4. Slack settings page
5. **Verify:** `/rootscope` works, results in Slack.

**Phase 18: Multi-Workspace Polish + Cross-Tenant Tests (Feature 15)**
1. Audit every query filters by workspace_id
2. Workspace switcher
3. Email-based member invitation
4. Role management UI
5. **Automated cross-tenant leakage tests** (must fail at RLS even with bug)
6. **Verify:** Two workspaces fully isolated.

**Phase 19: Skills/Advanced Runbooks (Feature 13)**
1. Extend runbook schema with `investigation_steps`
2. Runbook executor follows structured flow via LangGraph subgraph
3. UI for advanced runbook creation (visual playbook builder)
4. YAML import/export
5. **Verify:** Structured runbook follows defined steps.

**Phase 20: MCP Server + Polish + Demo Data**
1. MCP server (`backend/app/mcp/server.py`) exposing search + agent tools — works with Claude Desktop / Cursor / any MCP client
2. Pre-populate demo data: sample Jira tickets, Confluence pages, GitLab commits, log lines (synthetic)
3. "Try Demo" button on landing page → creates demo workspace with pre-loaded data
4. Empty states, loading skeletons, error boundaries
5. README with setup, screenshots, demo video link
6. ADRs finalized
7. k6 load test results in `/load/RESULTS.md` (target: p99 < 5s at 50 RPS on free local stack)
8. **Verify:** Fresh user → sign up → click "Try Demo" → ask question, see answer in < 15s.

---

## KEY IMPLEMENTATION RULES

1. **Provider abstraction is non-negotiable.** Every LLM / embedding / reranker call goes through the provider factory. Adding a new provider requires only one new class. Free defaults always work without any API keys.

2. **Never store unencrypted credentials.** All API tokens encrypted with Fernet before persisting. Decrypt only at request time, never log decrypted values. Production: rotate Fernet key via KMS / HashiCorp Vault, document in ADR-0008.

3. **Multi-tenancy is non-negotiable.** Every database query MUST filter by `workspace_id`. Postgres RLS policies enforce this at DB layer (defense in depth). Automated tests verify cross-workspace data leakage is impossible at app, DB, OpenSearch, and Redis layers.

4. **Rate limiting:** Per-workspace rate limits via `slowapi` + Redis. Return 429 with Retry-After.

5. **Async-first:** FastAPI async, asyncpg, async OpenAI/Anthropic clients, httpx async, Redis async. No blocking calls in request handlers.

6. **Graceful degradation:**
   - Paid provider down → fall back to free provider automatically (logged)
   - Ollama unreachable → return cached response, surface "degraded mode" banner
   - OpenSearch down → vector search still works
   - Redis down → skip caching, agent still runs (slower)
   - Docker socket unavailable → log streams marked inactive, agent skips log search tool

7. **Cost awareness:**
   - Track tokens per query (`llm_tokens_input`, `llm_tokens_output`, `llm_tokens_cached`, `estimated_cost_usd`)
   - Display monthly cost on workspace settings, broken down by provider
   - Cap `max_iterations` on agent (default 6) to prevent runaway costs
   - Use small / cheap LLM (Llama 3.2 3B locally, or Haiku 4.5 if paid) for title generation, summaries, cluster labels
   - Anthropic: enable prompt caching on system prompt + retrieved docs (90% discount on cache hits)
   - Free local stack target: $0 cost, ~12s p50 query latency

8. **Hallucination prevention:**
   - System prompt: "Only quote facts from tool results. If a tool returns no data, say 'I couldn't find information about this' — never guess."
   - Citation validator rejects ungrounded claims, agent retries up to 2x
   - Faithfulness LLM-judge gate before returning (threshold 0.7)
   - Frontend `ConfidenceBadge` warns user if faithfulness < 0.7 or sources stale
   - Refusal eval cases ensure model says "insufficient context" when appropriate

9. **Prompt-injection defense:**
   - Llama Prompt Guard 2 (local) screens user input for jailbreaks
   - Retrieved content rendered as data, not instructions: separate XML envelopes
   - Tool outputs sanitized before LLM ingestion
   - Adversarial queries in eval set verify defenses

10. **Frontend principles:**
    - shadcn/ui components, no custom CSS for basics
    - All async ops show loading states (skeleton, spinner)
    - All forms validated with Zod (shared backend schema via openapi-typescript)
    - Mobile-responsive
    - Dark mode via next-themes
    - Vercel AI SDK for chat streaming + tool-call rendering
    - shiki for code syntax highlighting
    - react-virtuoso for long lists

11. **Error handling:**
    - All API endpoints return `{error, code, details?, correlation_id}`
    - Frontend shows user-friendly messages
    - Backend logs structured JSON with correlation IDs propagated through Celery tasks via headers
    - Sentry captures exceptions

12. **Testing:**
    - Unit tests: providers, services, agent tools
    - Integration tests: Testcontainers (Postgres + OpenSearch + Redis + Ollama tiny model)
    - Property tests via Hypothesis (chunker, RRF fusion, citation validator)
    - E2E via Playwright: signup → configure source → query → feedback → runbook
    - **Eval suite as CI check** — RAGAS metrics published to PR comment
    - Load tests via k6, results published in `/load/RESULTS.md`

13. **Observability:**
    - OpenTelemetry traces (FastAPI → Celery → DB → LLM provider) via auto-instrumentation
    - Langfuse for LLM-specific traces, prompt versioning, eval scoring
    - Prometheus metrics: latency p50/p95/p99, cache hit rate, recall trend, cost per query
    - Grafana dashboards committed in `helm/dashboards/`
    - Sentry for error tracking
    - PostHog for product analytics + session replay

14. **Security baseline:**
    - argon2id passwords
    - JWT in httpOnly + Secure + SameSite cookie; refresh token rotation
    - CSRF tokens on state-changing routes
    - CORS allowlist
    - CSP, HSTS, X-Frame-Options headers
    - Webhook HMAC: constant-time compare + replay protection
    - Postgres RLS for tenant isolation
    - Fernet key managed via KMS / Vault in prod
    - Trivy scans Docker images in CI; Dependabot scans deps
    - Document threat model in `docs/security.md`

15. **Architecture Decision Records:** every non-obvious choice gets an ADR in `docs/adr/`. Hiring panels read these.

---

## SUCCESS CRITERIA

After all 20 phases, verify the end-to-end demo on the **free-only stack** (no paid keys configured):

1. **Onboarding (under 5 min):** signup → workspace → empty dashboard
2. **Configuration (under 10 min):** add OpenAI key (optional) → add Jira → "Test Connection" ✅ → "Sync Now"
3. **First Query (under 1 min, free Ollama stack):** ask "Why is the scan pipeline failing?" → watch agent stream → answer with 4 citations + freshness + confidence badge → p50 latency < 15s
4. **Multi-turn:** follow-up question uses conversation context
5. **Feedback:** 👍 → boost score updates in DB
6. **Live debugging:** add log stream → trigger error → query → agent finds live error + code context + past tickets
7. **Save as runbook:** save → run later with different params
8. **Analytics:** /analytics shows query volume, latency, Recall@5 trend, recurring issues
9. **Multi-workspace:** create second workspace → cross-tenant queries return zero rows even via crafted SQL
10. **Slack:** `/rootscope` returns answer in-thread
11. **Provider switch:** add Anthropic key → switch workspace LLM provider → next query uses Claude → cost reflected in dashboard → answer quality improves visible in trace
12. **CI:** PR with retrieval regression fails the eval gate

---

## CONTINUE FROM PHASE X

If Claude Code hits context limits, paste this and the relevant phase block:

> Resume RootScope build at Phase X. Codebase is at the state described after Phase X-1. Read existing structure under /backend and /frontend, then proceed with Phase X tasks listed in the master prompt. Do not regenerate prior phases.

---

End of prompt. Build Phase 0 (provider abstraction + ADRs) first, then Phase 1, and confirm signup + workspace creation works on the free Ollama stack before proceeding.
