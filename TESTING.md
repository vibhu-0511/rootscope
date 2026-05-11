# RootScope Test Plan — Production Ready

## Test Pyramid

| Layer        | Tool                          | Files | Coverage Target                              |
|--------------|-------------------------------|-------|----------------------------------------------|
| Unit         | pytest                        | ~25   | Pure functions, services, schemas — ≥ 90%    |
| Integration  | pytest + testcontainers       | ~20   | API + Postgres + Redis + OpenSearch — ≥ 80%  |
| Contract     | pytest + respx                | ~5    | Webhook sigs, MCP JSON-RPC, provider HTTP    |
| Security     | pytest                        | ~6    | RLS, JWT, signature replay, injection        |
| Frontend     | Vitest + Testing Library      | ~10   | Components, hooks — ≥ 70%                    |
| E2E          | Playwright                    | ~5    | Auth → ingest → ask → feedback flow          |
| Load         | k6                            | 4     | p95 < 2s @ 100 RPS, no resource leaks        |

## Phase-by-Phase Coverage Matrix

| Phase | Component                         | Unit | Integration | Security | E2E |
|-------|-----------------------------------|------|-------------|----------|-----|
| 1     | Auth (argon2 + JWT cookies + RLS) | ✅   | ✅          | ✅       | ✅  |
| 2     | Pluggable providers + factory     | ✅   | ✅          |          |     |
| 3     | Ingestion (chunker, embedder)     | ✅   | ✅          |          |     |
| 4     | Hybrid search + RRF + reranker    | ✅   | ✅          | ✅       |     |
| 5     | LangGraph agent (retry, validate) | ✅   | ✅          | ✅       | ✅  |
| 6     | Multi-turn conversations          | ✅   | ✅          |          |     |
| 7     | SSE streaming                     |      | ✅          |          | ✅  |
| 8     | Feedback (boost score clamping)   | ✅   | ✅          |          |     |
| 9     | Traces                            |      | ✅          |          |     |
| 10    | Webhook ingestion (HMAC + nonce)  | ✅   | ✅          | ✅       |     |
| 11    | Runbooks + parameter substitution | ✅   | ✅          |          |     |
| 12    | Docker log ingestion              | ✅   | ✅          |          |     |
| 13    | Code context (tree-sitter)        | ✅   |             |          |     |
| 14    | Incident timeline aggregation     | ✅   | ✅          |          |     |
| 15    | Eval (RAGAS + CI gate)            | ✅   | ✅          |          |     |
| 16    | HDBSCAN clustering                | ✅   | ✅          |          |     |
| 17    | Slack bot (signature + async)     | ✅   | ✅          | ✅       |     |
| 18    | Invitations + member roles        | ✅   | ✅          | ✅       |     |
| 19    | Investigation subgraph + YAML     | ✅   | ✅          |          |     |
| 20    | MCP server + demo seeder          | ✅   | ✅          |          |     |

## Critical Edge Cases

### Auth & RLS (Security)
- Expired access token → 401
- Refresh token rotation (replay → revoke chain)
- Wrong-token-type usage (refresh as access) → 401
- Cross-workspace document read attempt → empty result (RLS enforced)
- Missing X-Workspace-Id header → 400
- Non-member workspace access → 403
- Demoting last OWNER → 400
- Self-removal from workspace → 400

### Webhook Verification (Security)
- Valid HMAC + fresh timestamp → 202 + Celery enqueue
- Invalid signature → 401
- Stale timestamp (> 5min) → 401
- Replay (nonce already in Redis) → 409
- Malformed payload → 422 (no enqueue)
- Missing signing secret → 500 (config error)

### LangGraph Agent (Resilience)
- Retrieval returns 0 docs → "I don't know" answer (no hallucination)
- Provider timeout → fall back to next provider in factory order
- Validation step fails → retry once, then surface error
- Adversarial query (prompt injection) → refuse + log
- OOD query → refuse with confidence < threshold
- Empty workspace → graceful empty state

### Streaming (Robustness)
- Client disconnect mid-stream → cleanup task cancelled
- Slow consumer → backpressure (no memory growth)
- Provider error mid-stream → emit `error` event + close
- Multi-turn context truncation when over context window

### Search (Edge Cases)
- Empty query → 422
- Query with only stopwords → bypass to BM25
- Reranker missing → fall back to dense+sparse score
- 1M+ document workspace → pagination + LIMIT
- Unicode + emoji in query → properly tokenized

### Clustering (HDBSCAN)
- < 6 docs → return empty (too few)
- All points noise → 0 clusters, all marked noise
- Single dense cluster → 1 cluster + noise count = 0
- hdbscan package missing → graceful degradation

### Slack Bot (Security)
- Invalid signature → 401
- Stale timestamp (> 5min) → 401
- Unmapped Slack team → ephemeral error message
- LLM timeout → fallback message via response_url

### Invitations (Permissions)
- Wrong email accepting → 403
- Expired token → 410
- Already-accepted → 409
- Non-admin attempting invite → 403
- Self-removal → 400

### YAML Import/Export
- Malformed YAML → 422
- Missing required fields (name, query_template) → 422
- Oversize file (> 1MB) → 413
- Non-YAML mime type → 400
- Round-trip: export then re-import → identical content

### MCP Server
- Unknown tool name → JSON-RPC error -32601
- Tool handler exception → error response, isError=true
- API base unreachable → tool returns "Error: …"
- Missing workspace ID env → 400 from upstream

## Performance SLOs (Load Tests)

| Endpoint                  | Target P95    | Concurrency | Duration |
|---------------------------|---------------|-------------|----------|
| `GET /api/search`         | < 800 ms      | 100 RPS     | 5 min    |
| `POST /api/stream`        | TTFT < 1.5 s  | 30 concurrent | 5 min  |
| `POST /api/jira/webhook`  | < 200 ms      | 200 RPS     | 2 min    |
| `POST /api/clusters/trigger` | < 300 ms (enqueue) | 20 RPS | 1 min   |

## CI Gate

GitHub Actions workflow (`.github/workflows/test.yml`):
1. **Lint**: ruff check + mypy --strict
2. **Unit**: pytest tests/unit -v --cov=app --cov-fail-under=80
3. **Integration**: pytest tests/integration (testcontainers spin up real Postgres/Redis/OpenSearch)
4. **Security**: pytest tests/security (must pass; treat as P0)
5. **Frontend**: vitest run + tsc --noEmit
6. **E2E**: Playwright (smoke subset) on PR; full suite nightly
7. **Eval CI gate**: `python -m eval.ci_gate` (fail if recall_at_5 regression > 2pp)

## Coverage Reporting

```bash
# Backend
pytest --cov=app --cov-report=html --cov-report=term-missing
# Frontend
vitest run --coverage
```

Reports uploaded to Codecov; PR check requires no coverage decrease vs `main`.

## Run Locally

```bash
# Backend
cd backend
pip install -e ".[dev,eval]"
pytest                              # all
pytest tests/unit -v                # unit only (fast)
pytest tests/integration -v         # needs Docker (testcontainers)
pytest tests/security -v            # P0 security suite
pytest -k "webhook" -v              # filter by name
pytest --cov=app --cov-report=html  # with coverage

# Frontend
cd frontend
npm install
npm run test                        # vitest
npm run test:e2e                    # playwright

# Load
cd loadtest
k6 run search.k6.js                 # local
k6 cloud search.k6.js               # k6 Cloud
```
