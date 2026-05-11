# RootScope

**AI-powered debugging copilot** — paste an error or describe a problem, get a root-cause analysis with citations from your team's Jira tickets, Confluence pages, GitLab code, and live Docker logs.

---

## What it does

RootScope connects to your engineering knowledge sources and builds a searchable vector database. When you ask a question, a multi-step AI agent:

1. **Rewrites your query** into multiple semantic variants (multi-query + HyDE)
2. **Retrieves** relevant documents via hybrid search (dense vector + BM25 fusion with RRF)
3. **Generates** a grounded answer using only retrieved context (no hallucinations)
4. **Validates** every citation for faithfulness before returning a response

Responses stream in real time via Server-Sent Events. Every claim links back to the exact source document.

---

## Features

### Core Agent Pipeline
- **Hybrid search** — dense vector search (pgvector cosine similarity) + BM25 full-text (OpenSearch), fused via Reciprocal Rank Fusion
- **Multi-query expansion** — LLM rewrites query into 3 variants; HyDE embeds a hypothetical answer to improve recall
- **Reranking** — cross-encoder reranker re-scores top candidates before generation
- **Parent-child chunking** — child chunks (256 tokens) are embedded for precise retrieval; parent chunks (1024 tokens) are sent to the LLM for richer context
- **Faithfulness validation** — agent verifies citations against source text; retries generation if faithfulness fails
- **Semantic response cache** — Redis vector search caches answers; cosine similarity ≥ 0.92 returns cached response instantly

### Data Sources (connectors)
| Source | What's ingested |
|--------|----------------|
| Jira | Issues, comments, status, priority, labels |
| Confluence | Pages, spaces, post-mortems, ADRs, runbooks |
| GitLab | Files, commits, MRs, issues |
| Docker logs | Live log streams from running containers |
| Slack | Channel messages (webhook-based) |

### LLM / Embedding Providers (pluggable)
Free-first with 3-tier fallback per workspace:

| Provider | LLM | Embedding | Reranker |
|----------|-----|-----------|---------|
| Groq | ✓ (llama-3.3-70b) | — | — |
| Anthropic | ✓ (Claude 3.5 Sonnet/Haiku) | — | — |
| OpenAI | ✓ | ✓ (text-embedding-3-large) | — |
| Voyage AI | — | ✓ (voyage-3-large) | — |
| Ollama | ✓ (local) | ✓ (nomic-embed-text) | — |
| sentence-transformers | — | ✓ (all-MiniLM-L6-v2, local, default) | — |
| BGE-M3 / BGE Reranker | — | ✓ (1024-dim) | ✓ |
| Cohere | — | — | ✓ |

Each workspace configures its own provider + API key via the UI. System falls back to free local models if no key is set.

### Real-time Streaming
- SSE endpoint streams agent step events as they complete
- UI shows live step indicators: Expanding query → Searching → Generating → Validating
- Citations rendered inline with source URL and excerpt

### Multi-tenant Workspaces
- Invite-based team membership
- Per-workspace data sources, API keys, and document indexes
- Row-Level Security in Postgres ensures workspace isolation

### Runbooks
- Store parameterized runbooks (e.g., `kubectl rollout restart {{deployment}}`)
- AI agent can execute runbook steps with substituted parameters
- Version history and audit log

### Evaluation & Analytics
- Per-response faithfulness scoring
- Thumbs up/down feedback collected from users
- Analytics dashboard: query volume, latency, cache hit rate, cost per query
- Langfuse tracing integration for LLM observability

### Semantic Clustering
- HDBSCAN clustering of document embeddings
- Surfaced in UI as topic clusters across your knowledge base

### Slack Bot
- `/ask` slash command triggers the full agent pipeline
- Responses posted back to the channel with citations

---

## Architecture

```
┌─────────────────────────────────────────────────┐
│                  Browser / Slack                 │
└──────────────────┬──────────────────────────────┘
                   │ SSE / HTTP
┌──────────────────▼──────────────────────────────┐
│              FastAPI (port 8002)                 │
│  Auth │ Workspaces │ Data Sources │ Stream       │
└──────────────────┬──────────────────────────────┘
                   │
       ┌───────────▼──────────────┐
       │    LangGraph Agent       │
       │  rewrite → retrieve      │
       │  → generate → validate   │
       └───────────┬──────────────┘
           ┌───────┴───────┐
           │               │
    ┌──────▼──────┐  ┌─────▼──────┐
    │  pgvector   │  │ OpenSearch  │
    │ (dense vec) │  │   (BM25)   │
    └─────────────┘  └────────────┘
           │
    ┌──────▼──────┐  ┌─────────────┐  ┌───────────┐
    │   Postgres  │  │    Redis    │  │  Celery   │
    │  (primary)  │  │ (cache+SSE) │  │ (ingestion│
    └─────────────┘  └─────────────┘  │  workers) │
                                       └───────────┘
```

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend API | FastAPI, Python 3.12, asyncio |
| Agent framework | LangGraph (StateGraph) |
| Database | PostgreSQL 16 + pgvector extension |
| Full-text search | OpenSearch 2.13 |
| Cache / pub-sub | Redis Stack 7.4 |
| Task queue | Celery 5 + Redis broker |
| Auth | JWT (HS256) + argon2id password hashing |
| Migrations | Alembic |
| Observability | Langfuse, structlog |
| Frontend | Next.js 14 (App Router), TypeScript |
| UI components | shadcn/ui, Tailwind CSS, Radix UI |
| Streaming | Server-Sent Events (sse-starlette) |
| Containerisation | Docker Compose |

---

## Quick Start

### Prerequisites
- Docker + Docker Compose
- Python 3.12 (for native backend dev)
- Node.js 18+ (for frontend dev)
- A free [Groq API key](https://console.groq.com) (for LLM calls)

### 1. Clone and configure

```bash
git clone https://github.com/vibhu-0511/rootscope.git
cd rootscope

cp .env.example .env
# Edit .env — minimum required:
#   GROQ_API_KEY=your-key-here
#   FERNET_KEY=<run: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())">
#   JWT_SECRET=<64-char random string>
```

### 2. Start infrastructure

```bash
docker compose up postgres redis -d
# Optional: docker compose up opensearch -d  (enables BM25 hybrid search)
```

### 3. Run backend (native, recommended for dev)

```bash
cd backend
pip install -r requirements.txt   # or: pip install -e .

# Windows:
.\start_server.ps1    # edit file first to set your GROQ_API_KEY

# Mac/Linux:
export GROQ_API_KEY=your-key
uvicorn app.main:app --host 0.0.0.0 --port 8002 --log-level info
```

### 4. Run frontend

```bash
cd frontend
npm install
echo "NEXT_PUBLIC_API_URL=http://localhost:8002" > .env.local
npm run dev
```

### 5. Seed test data and verify

```bash
cd backend
python -m scripts.seed_small_test   # seeds 3 docs + runs end-to-end query test
```

Open [http://localhost:3000](http://localhost:3000), log in with `demo@rootscope.dev` / `RootScope2025!`, and ask: *"Why are API routes returning 404?"*

---

## Environment Variables

Copy `.env.example` to `.env` and fill in values. Key variables:

| Variable | Required | Description |
|----------|----------|-------------|
| `POSTGRES_URL` | ✓ | asyncpg connection string |
| `FERNET_KEY` | ✓ | Credential encryption key |
| `JWT_SECRET` | ✓ | JWT signing secret |
| `GROQ_API_KEY` | ✓ | Free LLM tier (llama-3.3-70b) |
| `OPENSEARCH_URL` | — | BM25 search (graceful fallback if absent) |
| `REDIS_URL` | — | Cache + Celery broker |
| `ANTHROPIC_API_KEY` | — | Claude models |
| `OPENAI_API_KEY` | — | GPT-4o + text-embedding-3 |
| `VOYAGE_API_KEY` | — | Voyage embeddings |
| `DEFAULT_EMBEDDING_PROVIDER` | — | `sentence_transformers` (default, local) |

---

## Project Structure

```
rootscope/
├── backend/
│   ├── app/
│   │   ├── agent/          # LangGraph agent: nodes, graph, state
│   │   ├── api/routes/     # 17 FastAPI routers
│   │   ├── core/           # auth, cache, rate limiting, telemetry
│   │   ├── db/             # Postgres + OpenSearch clients
│   │   ├── ingestion/      # chunker, contextual retrieval, sync pipeline
│   │   ├── models/         # SQLAlchemy ORM models
│   │   ├── providers/      # pluggable LLM / embedding / reranker
│   │   └── search/         # pipeline, vector search, BM25, RRF, rewriter
│   ├── alembic/            # DB migrations
│   ├── scripts/            # seed, cleanup utilities
│   └── tests/              # pytest unit + security tests
├── frontend/
│   ├── app/                # Next.js App Router pages
│   ├── components/         # shadcn/ui component library
│   └── lib/                # API client, auth helpers
├── docker-compose.yml
├── .env.example
└── mcp.json                # Claude Code MCP server config
```

---

## Windows-Specific Notes

Running natively on Windows requires one workaround: **PyArrow's DLL initializes using Windows IOCP primitives that conflict with asyncio's ProactorEventLoop when imported from a ThreadPoolExecutor thread**. The app handles this automatically via `_preimport_ml_libs()` in the lifespan startup — no action needed.

The `start_server.ps1` also sets `KMP_DUPLICATE_LIB_OK=TRUE` and `OMP_NUM_THREADS=1` to prevent Intel MKL / OpenMP conflicts.

---

## License

MIT
