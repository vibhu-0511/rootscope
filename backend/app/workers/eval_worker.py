"""Phase 15 — Celery eval worker (runs weekly via Beat)."""
from __future__ import annotations

import asyncio
import logging

from app.celery_app import celery_app

log = logging.getLogger(__name__)


@celery_app.task(name="app.workers.eval_worker.run_weekly_eval", bind=True, max_retries=1)
def run_weekly_eval(self, workspace_id: str) -> dict:
    """Run RAGAS evaluation suite for a workspace and store results."""
    try:
        import pathlib
        from eval.ragas_runner import run_evaluation, DATASET_PATH

        result = asyncio.run(
            run_evaluation(workspace_id, DATASET_PATH, store_results=True)
        )
        log.info(
            "Weekly eval complete for workspace=%s Recall@5=%.3f MRR=%.3f",
            workspace_id,
            result.get("recall_at_5", 0),
            result.get("mrr", 0),
        )
        return {k: v for k, v in result.items() if k != "per_query"}
    except Exception as exc:
        log.exception("Weekly eval failed for workspace=%s", workspace_id)
        raise self.retry(exc=exc, countdown=3600)
