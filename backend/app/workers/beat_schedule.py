"""Celery Beat periodic task schedule."""
from __future__ import annotations

from celery.schedules import crontab

from app.celery_app import celery_app

celery_app.conf.beat_schedule = {
    # Sync all active data sources every 6 hours
    "periodic-data-source-sync": {
        "task": "app.workers.ingestion_worker.run_periodic_sync",
        "schedule": crontab(minute=0, hour="*/6"),
    },
    # Ingest active Docker log streams every 5 minutes
    "periodic-docker-log-ingest": {
        "task": "app.workers.docker_log_worker.run_all_log_streams",
        "schedule": crontab(minute="*/5"),
    },
    # Weekly eval run (Sunday 2am UTC)
    "weekly-eval": {
        "task": "app.workers.eval_worker.run_all_workspace_evals",
        "schedule": crontab(minute=0, hour=2, day_of_week=0),
    },
    # Nightly issue clustering (1am UTC every day)
    "nightly-issue-clustering": {
        "task": "app.workers.cluster_worker.run_all_workspace_clusters",
        "schedule": crontab(minute=0, hour=1),
    },
}

celery_app.conf.timezone = "UTC"
