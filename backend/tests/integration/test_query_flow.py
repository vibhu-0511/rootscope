"""Integration tests: query/search endpoints (Phases 5-9).

Sync httpx.Client — hits live backend at http://localhost:8000.
workspace_id is passed via X-Workspace-Id header, NOT request body.
"""
from __future__ import annotations

import uuid
import httpx
import pytest


def _hw(auth_headers: dict, workspace_id: str) -> dict:
    """Merge auth headers with workspace header."""
    return {**auth_headers, "X-Workspace-Id": workspace_id}


class TestQueryEndpoint:
    def test_query_returns_answer(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        resp = live_client.post(
            "/api/query",
            json={"query": "What causes high API latency?"},
            headers=_hw(auth_headers, workspace_id),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "answer" in data
        assert isinstance(data["answer"], str)

    def test_query_includes_citations_field(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        resp = live_client.post(
            "/api/query",
            json={"query": "deployment errors"},
            headers=_hw(auth_headers, workspace_id),
        )
        assert resp.status_code == 200
        assert "citations" in resp.json()
        assert isinstance(resp.json()["citations"], list)

    def test_query_requires_auth(
        self, live_client: httpx.Client, workspace_id: str
    ):
        resp = live_client.post(
            "/api/query",
            json={"query": "test"},
            headers={"X-Workspace-Id": workspace_id},
        )
        assert resp.status_code == 401

    def test_empty_query_rejected(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        resp = live_client.post(
            "/api/query",
            json={"query": ""},
            headers=_hw(auth_headers, workspace_id),
        )
        # minLength=1 so 422 expected
        assert resp.status_code in (400, 422)

    def test_query_no_workspace_header_rejected(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
    ):
        resp = live_client.post(
            "/api/query",
            json={"query": "test"},
            headers=auth_headers,  # no X-Workspace-Id
        )
        assert resp.status_code in (400, 403, 422)


class TestConversations:
    def test_list_conversations(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        resp = live_client.get(
            "/api/conversations",
            headers=_hw(auth_headers, workspace_id),
        )
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_conversation_detail(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        hw = _hw(auth_headers, workspace_id)
        conversations = live_client.get("/api/conversations", headers=hw).json()
        if not conversations:
            pytest.skip("No conversations yet — run query first")
        conv_id = conversations[0]["id"]
        resp = live_client.get(f"/api/conversations/{conv_id}", headers=hw)
        assert resp.status_code == 200
        assert resp.json()["id"] == conv_id

    def test_conversation_messages(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        hw = _hw(auth_headers, workspace_id)
        conversations = live_client.get("/api/conversations", headers=hw).json()
        if not conversations:
            pytest.skip("No conversations yet")
        conv_id = conversations[0]["id"]
        resp = live_client.get(f"/api/conversations/{conv_id}/messages", headers=hw)
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)


class TestDataSources:
    def test_list_data_sources(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        resp = live_client.get(
            "/api/data-sources",
            headers=_hw(auth_headers, workspace_id),
        )
        assert resp.status_code == 200
        sources = resp.json()
        assert isinstance(sources, list)

    def test_get_data_source(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        hw = _hw(auth_headers, workspace_id)
        sources = live_client.get("/api/data-sources", headers=hw).json()
        if not sources:
            pytest.skip("No data sources in demo workspace")
        ds_id = sources[0]["id"]
        resp = live_client.get(f"/api/data-sources/{ds_id}", headers=hw)
        assert resp.status_code == 200
        assert resp.json()["id"] == ds_id

    def test_data_source_requires_auth(
        self, live_client: httpx.Client, workspace_id: str
    ):
        resp = live_client.get(
            "/api/data-sources",
            headers={"X-Workspace-Id": workspace_id},
        )
        assert resp.status_code == 401
