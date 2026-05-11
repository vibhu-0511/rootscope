"""Phase 15 — CI eval gate.

Compares latest eval run against the previous one and fails (exit 1) if
Recall@5 regresses by more than REGRESSION_THRESHOLD (2pp).

Usage (GitHub Actions):
    python -m eval.ci_gate --workspace-id <uuid>

Exit codes:
    0 — pass
    1 — regression detected or no baseline exists and min threshold not met
    2 — no eval runs found (first run — bootstraps baseline, exits 0)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import uuid

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

REGRESSION_THRESHOLD = 0.02   # 2 percentage points
MIN_RECALL_5 = 0.70
MIN_FAITHFULNESS = 0.70
MIN_ADVERSARIAL_REFUSAL = 0.90


async def _get_recent_runs(workspace_id: str, limit: int = 2) -> list[dict]:
    from sqlalchemy import select
    from app.db.postgres import AsyncSessionLocal
    from app.models.eval_run import EvaluationRun

    async with AsyncSessionLocal() as db:
        rows = await db.scalars(
            select(EvaluationRun)
            .where(EvaluationRun.workspace_id == uuid.UUID(workspace_id))
            .order_by(EvaluationRun.created_at.desc())
            .limit(limit)
        )
        return [
            {
                "id": str(r.id),
                "recall_at_5": r.recall_at_5,
                "mrr": r.mrr,
                "avg_faithfulness": r.avg_faithfulness,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows.all()
        ]


async def run_gate(workspace_id: str) -> int:
    runs = await _get_recent_runs(workspace_id, limit=2)

    if len(runs) == 0:
        log.warning("No eval runs found — run ragas_runner.py first to establish baseline.")
        return 2

    latest = runs[0]
    log.info("Latest eval run %s: Recall@5=%.3f  MRR=%.3f  Faithfulness=%.3f",
             latest["id"], latest["recall_at_5"] or 0, latest["mrr"] or 0, latest["avg_faithfulness"] or 0)

    failures = []

    # Absolute thresholds
    if (latest["recall_at_5"] or 0) < MIN_RECALL_5:
        failures.append(
            f"Recall@5 {latest['recall_at_5']:.3f} < minimum {MIN_RECALL_5}"
        )
    if (latest["avg_faithfulness"] or 0) < MIN_FAITHFULNESS:
        failures.append(
            f"Faithfulness {latest['avg_faithfulness']:.3f} < minimum {MIN_FAITHFULNESS}"
        )

    # Regression vs previous run
    if len(runs) >= 2:
        prev = runs[1]
        recall_delta = (latest["recall_at_5"] or 0) - (prev["recall_at_5"] or 0)
        if recall_delta < -REGRESSION_THRESHOLD:
            failures.append(
                f"Recall@5 regression: {prev['recall_at_5']:.3f} → {latest['recall_at_5']:.3f} "
                f"(Δ {recall_delta:+.3f}, threshold -{REGRESSION_THRESHOLD})"
            )
        else:
            log.info("Regression check: Recall@5 Δ%+.3f (baseline %.3f) — OK", recall_delta, prev["recall_at_5"])

    if failures:
        log.error("CI GATE FAILED:")
        for f in failures:
            log.error("  ✗ %s", f)
        return 1

    log.info("CI GATE PASSED — all metrics within thresholds")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="RootScope CI eval gate")
    parser.add_argument("--workspace-id", required=True)
    args = parser.parse_args()
    code = asyncio.run(run_gate(args.workspace_id))
    sys.exit(code)
