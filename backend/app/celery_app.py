"""Celery app — ingestion, Docker log tailing, scheduled eval jobs."""

from __future__ import annotations

from celery import Celery

from app.config import get_settings

_settings = get_settings()

celery_app = Celery(
    "rootscope",
    broker=_settings.celery_broker_url,
    backend=_settings.celery_result_backend,
    include=[
        "app.workers.ingestion_worker",
        # Phase 12: "app.workers.docker_log_worker",
        # Phase 15: "app.workers.eval_worker",
        # Phase 16: "app.workers.cluster_worker",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_default_queue="default",
    task_routes={
        "ingestion.run_sync": {"queue": "ingestion"},
    },
)
