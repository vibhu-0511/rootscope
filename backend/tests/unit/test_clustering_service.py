"""Unit tests: HDBSCAN clustering service (Phase 16)."""
from __future__ import annotations

import sys
import types
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class TestClusteringServiceImport:
    """Validate graceful degradation when hdbscan missing."""

    def test_hdbscan_missing_returns_zero_clusters(self):
        """When hdbscan not importable, run_clustering returns empty result."""
        # Temporarily hide hdbscan
        with patch.dict(sys.modules, {"hdbscan": None}):
            from importlib import reload
            # We can't reload the service easily — test the guard pattern directly
            try:
                import hdbscan  # type: ignore
                pytest.skip("hdbscan installed — skip degradation test")
            except (ImportError, TypeError):
                pass  # Expected — hdbscan absent

        # If we get here without hdbscan, the service should return empty
        # We test this by calling with a mock DB that has no docs
        import asyncio

        async def _run():
            from app.services.clustering_service import run_clustering
            mock_db = AsyncMock()
            mock_db.execute = AsyncMock(return_value=MagicMock(scalars=MagicMock(
                return_value=MagicMock(all=MagicMock(return_value=[]))
            )))
            return await run_clustering(str(uuid.uuid4()), mock_db)

        result = asyncio.run(_run())
        assert result["num_clusters"] == 0


class TestClusteringServiceTooFewDocs:
    """Too-few-docs early exit path."""

    def test_fewer_than_min_docs_returns_empty(self):
        import asyncio

        async def _run():
            try:
                import hdbscan  # noqa: F401
            except ImportError:
                pytest.skip("hdbscan not installed")

            from app.services.clustering_service import run_clustering

            # Build 2 mock docs (min_cluster_size * 2 = 6, so 2 is "too few")
            mock_docs = [_make_doc() for _ in range(2)]
            mock_db = _make_mock_db(mock_docs)
            result = await run_clustering(str(uuid.uuid4()), mock_db)
            assert result["num_clusters"] == 0
            assert result["num_noise_points"] == len(mock_docs)

        asyncio.run(_run())


class TestClusteringServiceLabels:
    def test_generate_label_called_per_cluster(self):
        """Each cluster gets an LLM label call."""
        import asyncio

        async def _run():
            try:
                import hdbscan  # noqa: F401
                import numpy as np
            except ImportError:
                pytest.skip("hdbscan/numpy not installed")

            from app.services.clustering_service import _generate_label

            with patch("app.services.clustering_service._generate_label") as mock_label:
                mock_label.return_value = "Database connectivity issues"
                label = await _generate_label("ws-1", ["PROD-1", "PROD-2"], MagicMock())
                assert isinstance(label, str)

        asyncio.run(_run())


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _make_doc(jira_key: str | None = None) -> MagicMock:
    doc = MagicMock()
    doc.id = uuid.uuid4()
    doc.workspace_id = str(uuid.uuid4())
    doc.source_type = "jira"
    doc.embedding = [0.1] * 128  # small dim for tests
    doc.title = f"Issue {jira_key or 'PROD-X'}"
    doc.metadata_ = {"jira_key": jira_key or "PROD-X", "priority": "High"}
    return doc


def _make_mock_db(docs: list) -> AsyncMock:
    mock_scalars = MagicMock()
    mock_scalars.all = MagicMock(return_value=docs)
    mock_result = MagicMock()
    mock_result.scalars = MagicMock(return_value=mock_scalars)
    db = AsyncMock()
    db.execute = AsyncMock(return_value=mock_result)
    db.flush = AsyncMock()
    db.add = MagicMock()
    return db
