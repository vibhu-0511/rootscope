"""Seed 3 test docs and run a full pipeline query to verify end-to-end."""
import asyncio
import hashlib
import uuid
from sqlalchemy import select, text


ATLASSIAN_BASE = "https://vibhanshudutt0511.atlassian.net"

TEST_DOCS = [
    {
        "source_id": "KAN-5",
        "title": "[KAN-5] Bug: HTTP 404 on all /api/* routes — API gateway routing failure",
        "content": """Bug: HTTP 404 on all /api/* routes after blue-green deploy

Root cause:
Kong API gateway upstream target was not updated after blue-green deploy.
New pods registered on port 8001 but Kong still routing to old pods on port 8000.
Health checks passed (pods were healthy) but wrong port = 404 on every request.

Fix applied:
Updated Kong upstream target via Admin API:
  PATCH /upstreams/rootscope-backend/targets/<old-target-id>  (disable)
  POST  /upstreams/rootscope-backend/targets  {"target": "new-pod-ip:8001", "weight": 100}
Verified: curl http://api-gw/api/health -> 200 OK

Prevention:
Added post-deploy smoke test: curl -f $API_GW/api/health || exit 1
Added Kong upstream target update to deploy pipeline step.

Status: Done. Resolved in 47 minutes.""",
        "source_url": f"{ATLASSIAN_BASE}/browse/KAN-5",
        "source_type": "jira",
        "metadata": {"status": "Done", "priority": "Critical", "project_key": "KAN"},
    },
    {
        "source_id": "page_393217",
        "title": "INC-2024-047: API Gateway 404 Cascade (P1)",
        "content": """Post-Mortem: INC-2024-047 — API Gateway 404 Cascade

Severity: P1 | Duration: 47 min | Users affected: 2,800 | Revenue impact: $12,400

Timeline:
14:23 UTC - Blue-green deploy triggered for v2.4.1
14:31 UTC - PagerDuty alert: error_rate > 5%
14:38 UTC - All /api/* routes returning HTTP 404
14:47 UTC - Root cause identified: Kong upstream pointing to old port 8000
15:10 UTC - Kong upstream target updated to port 8001, incident resolved

Root Cause:
Deploy pipeline updated pod IPs but did not update Kong upstream target port.
New pods listen on 8001 (changed in v2.4.0), Kong config never updated.

Fix:
Updated Kong upstream via Admin API. Added smoke test to CI pipeline.

Action Items:
1. Add post-deploy smoke test: curl -f $API_GW/api/health (DONE)
2. Automate Kong upstream sync in Helm chart (IN PROGRESS)
3. Add synthetic monitoring on /api/health every 30s (DONE)""",
        "source_url": f"{ATLASSIAN_BASE}/wiki/spaces/SD/pages/393217",
        "source_type": "confluence",
        "metadata": {"space_key": "SD", "type": "post-mortem"},
    },
    {
        "source_id": "page_393289",
        "title": "ADR-0001: Pluggable LLM/Embedding/Reranker Provider Abstraction",
        "content": """ADR-0001: Pluggable LLM/Embedding/Reranker Provider Abstraction

Status: Accepted

Context:
RootScope needs to support multiple LLM providers (Anthropic, OpenAI, Groq, Ollama).
Hard-coding one provider creates vendor lock-in and prevents cost optimization.

Decision:
All LLM, embedding, and reranker calls go through abstract base classes:
  LLMProvider, EmbeddingProvider, RerankerProvider
Provider resolved per-workspace via factory with 3-tier fallback:
  1. Workspace-configured provider + API key
  2. Groq free tier (GROQ_API_KEY in env)
  3. Ollama local (always available, zero cost)

Consequences:
+ Workspace can switch providers without code change
+ Free tier fallback ensures system always works
+ Provider-specific optimizations (prompt caching, batching) encapsulated
- Factory adds indirection; harder to trace which model answered""",
        "source_url": f"{ATLASSIAN_BASE}/wiki/spaces/SD/pages/393289",
        "source_type": "confluence",
        "metadata": {"space_key": "SD", "type": "adr"},
    },
]


async def seed_small() -> tuple[str, str, str]:
    """Returns (workspace_id, jira_ds_id, conf_ds_id)."""
    from app.db.postgres import SessionLocal
    from app.models import DataSource, SyncState, Workspace
    from app.models.document import Document
    from app.providers.embedding.factory import get_embedding_provider

    print("[INFO] Loading embedder...")
    embedder = get_embedding_provider()
    print(f"[OK] Embedder: {type(embedder).__name__}")

    async with SessionLocal() as db:
        r = await db.execute(select(Workspace).limit(1))
        workspace = r.scalar_one()
        workspace_id = str(workspace.id)
        print(f"[OK] Workspace: {workspace.name} ({workspace_id})")

        await db.execute(text(f"SET LOCAL app.workspace_id = '{workspace_id}'"))

        # Ensure data sources exist
        ds_ids = {}
        for src_type, name, config in [
            ("jira", "NexaStack Jira (KAN)", {"base_url": ATLASSIAN_BASE, "project_key": "KAN"}),
            ("confluence", "NexaStack Confluence (SD)", {"base_url": ATLASSIAN_BASE, "space_key": "SD"}),
        ]:
            r = await db.execute(
                select(DataSource).where(
                    DataSource.workspace_id == workspace.id,
                    DataSource.source_type == src_type,
                )
            )
            ds = r.scalar_one_or_none()
            if not ds:
                ds = DataSource(
                    id=uuid.uuid4(),
                    workspace_id=workspace.id,
                    source_type=src_type,
                    name=name,
                    config=config,
                    credentials_enc=b"placeholder",
                    last_sync_status="seeded",
                )
                db.add(ds)
                ss = SyncState(
                    id=uuid.uuid4(),
                    data_source_id=ds.id,
                    workspace_id=workspace.id,
                    status="completed",
                    docs_indexed=0,
                )
                db.add(ss)
                await db.flush()
                print(f"[OK] Created DS: {src_type} ({ds.id})")
            else:
                print(f"[INFO] DS exists: {src_type} ({ds.id})")
            ds_ids[src_type] = str(ds.id)

        inserted = skipped = 0
        for doc_data in TEST_DOCS:
            content = doc_data["content"].strip()
            content_hash = hashlib.sha256(content.encode()).hexdigest()
            ds_id = ds_ids[doc_data["source_type"]]

            existing = await db.scalar(
                select(Document).where(
                    Document.workspace_id == workspace.id,
                    Document.content_hash == content_hash,
                )
            )
            if existing:
                skipped += 1
                print(f"  [SKIP] {doc_data['source_id']}")
                continue

            try:
                result = await embedder.embed(content)
                embedding = result.dense
                print(f"  [OK] Embedded {doc_data['source_id']} ({len(embedding)}-dim)")
            except Exception as e:
                print(f"  [WARN] Embed failed: {e}. Skipping.")
                continue

            doc = Document(
                id=uuid.uuid4(),
                workspace_id=workspace.id,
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

        await db.commit()
        print(f"\n[DONE] Inserted {inserted}, skipped {skipped}")
        return workspace_id, ds_ids["jira"], ds_ids["confluence"]


async def test_query(workspace_id: str) -> None:
    """Run a query through the full agent graph and print results."""
    from app.agent.graph import build_agent_graph
    from app.agent.state import AgentState
    from app.db.postgres import SessionLocal
    from sqlalchemy import text

    print("\n--- QUERY TEST ---")
    query = "Why are all API routes returning 404? What was the root cause and fix?"
    print(f"Query: {query}\n")

    async with SessionLocal() as db:
        await db.execute(text(f"SET LOCAL app.workspace_id = '{workspace_id}'"))
        graph = build_agent_graph(db=db, workspace_keys={})
        initial_state: AgentState = {
            "query": query,
            "workspace_id": workspace_id,
            "conversation_history": [],
            "rewritten_queries": [],
            "retrieved_docs": [],
            "reranked_docs": [],
            "draft_response": "",
            "final_response": "",
            "citations": [],
            "faithfulness_ok": False,
            "retry_count": 0,
            "tool_calls_log": [],
            "_model_used": "",
            "_ti": 0, "_to": 0, "_tc": 0, "_cost": 0.0,
        }

        result = await graph.ainvoke(initial_state)

    print("=== FINAL RESPONSE ===")
    print(result.get("final_response", "(empty)"))
    print("\n=== CITATIONS ===")
    for c in result.get("citations", []):
        print(f"  [{c.get('index')}] {c.get('title')} -- {c.get('source_url')}")
    print(f"\nModel: {result.get('_model_used')} | tokens_in={result.get('_ti')} out={result.get('_to')}")
    print(f"Faithfulness OK: {result.get('faithfulness_ok')}")
    print(f"Docs retrieved: {len(result.get('retrieved_docs', []))}")


async def main() -> None:
    workspace_id, _, _ = await seed_small()
    await test_query(workspace_id)


if __name__ == "__main__":
    asyncio.run(main())
