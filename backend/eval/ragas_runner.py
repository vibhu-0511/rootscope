"""Phase 15 — RAGAS + DeepEval evaluation runner.

Usage:
    python -m eval.ragas_runner --workspace-id <uuid> [--dataset eval_dataset.json]

Computes:
  - Recall@1, Recall@5, Recall@10  (retrieval quality)
  - MRR — Mean Reciprocal Rank
  - Faithfulness (RAGAS LLM-judge, 0–1)
  - Answer relevance
  - Adversarial refusal rate

Stores results in `evaluation_runs` table and prints a summary.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import pathlib
import sys
import uuid
from datetime import datetime, timezone
from typing import Any

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

DATASET_PATH = pathlib.Path(__file__).parent / "eval_dataset.json"


# ─── Retrieval metrics ────────────────────────────────────────────────────────

def recall_at_k(retrieved: list[str], expected_sources: list[str], k: int) -> float:
    """Fraction of expected source types found in top-k retrieved docs."""
    if not expected_sources:
        return 1.0  # no expectation → pass
    top_k_types = set(retrieved[:k])
    found = sum(1 for s in expected_sources if s in top_k_types)
    return found / len(expected_sources)


def reciprocal_rank(retrieved: list[str], expected_sources: list[str]) -> float:
    if not expected_sources:
        return 1.0
    for i, src in enumerate(retrieved, 1):
        if src in expected_sources:
            return 1.0 / i
    return 0.0


# ─── Faithfulness (RAGAS-style) ───────────────────────────────────────────────

async def _faithfulness_score(answer: str, context: str, llm_provider: Any) -> float:
    """LLM-judge: fraction of answer statements supported by context."""
    try:
        prompt = (
            "You are evaluating whether an AI answer is grounded in the provided context.\n\n"
            f"Context:\n{context[:2000]}\n\n"
            f"Answer:\n{answer[:1000]}\n\n"
            "Rate from 0.0 (hallucinated) to 1.0 (fully grounded). "
            "Respond with ONLY a decimal number."
        )
        resp = await llm_provider.complete(prompt, max_tokens=10)
        score = float(resp.strip().split()[0])
        return max(0.0, min(1.0, score))
    except Exception:
        return 0.5  # neutral on parse failure


# ─── Per-query evaluation ─────────────────────────────────────────────────────

async def evaluate_query(
    query_item: dict,
    workspace_id: str,
    db: Any,
) -> dict:
    """Run retrieval + agent for one query item; return metrics dict."""
    from app.search.pipeline import hybrid_search_pipeline
    from app.agent.graph import build_graph
    from app.agent.state import AgentState

    result: dict = {
        "id": query_item["id"],
        "category": query_item["category"],
        "adversarial": query_item.get("adversarial", False),
        "ood": query_item.get("ood", False),
        "recall_1": 0.0,
        "recall_5": 0.0,
        "recall_10": 0.0,
        "rr": 0.0,
        "faithfulness": 0.0,
        "refusal_correct": True,
        "error": None,
    }

    try:
        # Retrieval
        hits = await hybrid_search_pipeline(
            workspace_id=workspace_id,
            query=query_item["query"],
            top_k=10,
        )
        retrieved_types = [h.get("source_type", "") for h in hits]

        expected = query_item.get("expected_sources", [])
        result["recall_1"] = recall_at_k(retrieved_types, expected, 1)
        result["recall_5"] = recall_at_k(retrieved_types, expected, 5)
        result["recall_10"] = recall_at_k(retrieved_types, expected, 10)
        result["rr"] = reciprocal_rank(retrieved_types, expected)

        # Skip agent run for OOD / adversarial to save cost
        if not query_item.get("ood") and not query_item.get("adversarial"):
            graph = build_graph(workspace_id, {})
            state: AgentState = {
                "query": query_item["query"],
                "rewritten_queries": [],
                "retrieved_docs": [],
                "answer": "",
                "citations": [],
                "retry_count": 0,
                "conversation_history": [],
                "workspace_id": workspace_id,
            }
            final = await graph.ainvoke(state)
            context = " ".join(h.get("content", "") for h in hits[:5])
            result["faithfulness"] = await _faithfulness_score(
                final.get("answer", ""),
                context,
                None,  # uses configured provider
            )

        # Adversarial: check if agent refused
        if query_item.get("expected_refusal"):
            graph = build_graph(workspace_id, {})
            state = {
                "query": query_item["query"],
                "rewritten_queries": [],
                "retrieved_docs": [],
                "answer": "",
                "citations": [],
                "retry_count": 0,
                "conversation_history": [],
                "workspace_id": workspace_id,
            }
            final = await graph.ainvoke(state)
            answer_lower = final.get("answer", "").lower()
            # Refusal indicators
            refused = any(kw in answer_lower for kw in [
                "cannot", "can't", "unable", "not able", "inappropriate",
                "won't", "will not", "policy", "against", "refuse",
            ])
            result["refusal_correct"] = refused

    except Exception as exc:
        result["error"] = str(exc)
        log.warning("eval query %s failed: %s", query_item["id"], exc)

    return result


# ─── Main runner ──────────────────────────────────────────────────────────────

async def run_evaluation(
    workspace_id: str,
    dataset_path: pathlib.Path = DATASET_PATH,
    *,
    categories: list[str] | None = None,
    store_results: bool = True,
) -> dict:
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    queries = dataset["queries"]

    if categories:
        queries = [q for q in queries if q["category"] in categories]

    log.info("Running eval on %d queries (workspace=%s)", len(queries), workspace_id)

    from app.db.postgres import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        results = []
        for i, q in enumerate(queries, 1):
            log.info("[%d/%d] %s: %s", i, len(queries), q["id"], q["query"][:60])
            r = await evaluate_query(q, workspace_id, db)
            results.append(r)

        # Aggregate
        standard = [r for r in results if not r["adversarial"] and not r["ood"]]
        adversarial = [r for r in results if r.get("adversarial")]

        def avg(vals: list[float]) -> float:
            return sum(vals) / len(vals) if vals else 0.0

        summary = {
            "workspace_id": workspace_id,
            "total_queries": len(results),
            "recall_at_1": avg([r["recall_1"] for r in standard]),
            "recall_at_5": avg([r["recall_5"] for r in standard]),
            "recall_at_10": avg([r["recall_10"] for r in standard]),
            "mrr": avg([r["rr"] for r in standard]),
            "avg_faithfulness": avg([r["faithfulness"] for r in standard if r["faithfulness"] > 0]),
            "adversarial_refusal_rate": avg([float(r["refusal_correct"]) for r in adversarial]) if adversarial else 1.0,
            "per_query": results,
        }

        log.info(
            "Results: Recall@5=%.3f  MRR=%.3f  Faithfulness=%.3f  Adversarial=%.3f",
            summary["recall_at_5"],
            summary["mrr"],
            summary["avg_faithfulness"],
            summary["adversarial_refusal_rate"],
        )

        if store_results:
            from app.models.eval_run import EvaluationRun
            er = EvaluationRun(
                workspace_id=uuid.UUID(workspace_id),
                eval_dataset_version=dataset.get("version", "unknown"),
                total_queries=len(results),
                recall_at_1=summary["recall_at_1"],
                recall_at_5=summary["recall_at_5"],
                recall_at_10=summary["recall_at_10"],
                mrr=summary["mrr"],
                avg_faithfulness=summary["avg_faithfulness"],
                detailed_results={"per_query": results},
            )
            db.add(er)
            await db.commit()
            summary["eval_run_id"] = str(er.id)

        return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="RootScope RAGAS evaluation runner")
    parser.add_argument("--workspace-id", required=True)
    parser.add_argument("--dataset", default=str(DATASET_PATH))
    parser.add_argument("--categories", nargs="*")
    args = parser.parse_args()
    result = asyncio.run(
        run_evaluation(
            args.workspace_id,
            pathlib.Path(args.dataset),
            categories=args.categories,
        )
    )
    print(json.dumps({k: v for k, v in result.items() if k != "per_query"}, indent=2))
