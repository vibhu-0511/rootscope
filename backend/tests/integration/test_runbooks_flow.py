"""Integration tests: runbook CRUD + execution (Phase 11 + 19).

Sync httpx.Client — hits live backend at http://localhost:8000.
"""
from __future__ import annotations

import uuid
import httpx
import pytest

RUNBOOK_PAYLOAD = {
    "name": "Test Runbook",
    "description": "Created by integration test",
    "query_template": "Why is {{service}} failing?",
    "parameters": [
        {"name": "service", "description": "Service name", "required": True}
    ],
    "investigation_steps": [],
    "tags": ["test"],
    "is_public": True,
}


def _hw(auth_headers: dict, workspace_id: str) -> dict:
    return {**auth_headers, "X-Workspace-Id": workspace_id}


class TestRunbookCRUD:
    def test_create_runbook(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        resp = live_client.post(
            "/api/runbooks",
            json=RUNBOOK_PAYLOAD,
            headers=_hw(auth_headers, workspace_id),
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "Test Runbook"
        assert "id" in data

    def test_list_runbooks(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        resp = live_client.get(
            "/api/runbooks",
            headers=_hw(auth_headers, workspace_id),
        )
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_get_runbook(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        hw = _hw(auth_headers, workspace_id)
        create_resp = live_client.post("/api/runbooks", json=RUNBOOK_PAYLOAD, headers=hw)
        rb_id = create_resp.json()["id"]
        resp = live_client.get(f"/api/runbooks/{rb_id}", headers=hw)
        assert resp.status_code == 200
        assert resp.json()["id"] == rb_id

    def test_update_runbook(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        hw = _hw(auth_headers, workspace_id)
        create_resp = live_client.post("/api/runbooks", json=RUNBOOK_PAYLOAD, headers=hw)
        rb_id = create_resp.json()["id"]
        resp = live_client.put(
            f"/api/runbooks/{rb_id}",
            json={"name": "Updated Runbook"},
            headers=hw,
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "Updated Runbook"

    def test_delete_runbook(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        hw = _hw(auth_headers, workspace_id)
        create_resp = live_client.post("/api/runbooks", json=RUNBOOK_PAYLOAD, headers=hw)
        rb_id = create_resp.json()["id"]
        resp = live_client.delete(f"/api/runbooks/{rb_id}", headers=hw)
        assert resp.status_code in (200, 204)  # router may return 200 or 204
        # Confirm deleted
        get_resp = live_client.get(f"/api/runbooks/{rb_id}", headers=hw)
        assert get_resp.status_code == 404

    def test_get_nonexistent_runbook_404(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        resp = live_client.get(
            f"/api/runbooks/{uuid.uuid4()}",
            headers=_hw(auth_headers, workspace_id),
        )
        assert resp.status_code == 404

    def test_runbook_requires_auth(self, live_client: httpx.Client, workspace_id: str):
        resp = live_client.get(
            "/api/runbooks",
            headers={"X-Workspace-Id": workspace_id},
        )
        assert resp.status_code == 401


class TestRunbookExecution:
    def test_run_runbook_with_params(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        hw = _hw(auth_headers, workspace_id)
        create_resp = live_client.post("/api/runbooks", json=RUNBOOK_PAYLOAD, headers=hw)
        rb_id = create_resp.json()["id"]

        resp = live_client.post(
            f"/api/runbooks/{rb_id}/run",
            json={"parameters": {"service": "payment-service"}},
            headers=hw,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "answer" in data
        assert "resolved_query" in data
        assert "payment-service" in data["resolved_query"]

    def test_run_missing_required_param_returns_422(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        hw = _hw(auth_headers, workspace_id)
        create_resp = live_client.post("/api/runbooks", json=RUNBOOK_PAYLOAD, headers=hw)
        rb_id = create_resp.json()["id"]

        resp = live_client.post(
            f"/api/runbooks/{rb_id}/run",
            json={"parameters": {}},  # missing 'service'
            headers=hw,
        )
        assert resp.status_code == 422

    def test_from_query_creates_runbook(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        hw = _hw(auth_headers, workspace_id)
        resp = live_client.post(
            "/api/runbooks/from-query",
            json={
                "name": "From Query Test",
                "description": "Auto-created",
                "query": "Why is {{component}} failing after {{event}}?",
                "tags": ["auto"],
            },
            headers=hw,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "From Query Test"
        # Parameters should be auto-detected from {{placeholders}}
        param_names = {p["name"] for p in data["parameters"]}
        assert "component" in param_names
        assert "event" in param_names


class TestRunbookImportExport:
    def test_export_runbook_yaml(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        hw = _hw(auth_headers, workspace_id)
        create_resp = live_client.post("/api/runbooks", json=RUNBOOK_PAYLOAD, headers=hw)
        rb_id = create_resp.json()["id"]

        resp = live_client.get(f"/api/runbooks/{rb_id}/export", headers=hw)
        assert resp.status_code == 200
        assert "name:" in resp.text
        assert "query_template:" in resp.text

    def test_import_runbook_yaml(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
        workspace_id: str,
    ):
        hw = _hw(auth_headers, workspace_id)
        yaml_content = b"""name: Imported Runbook
query_template: What broke in {{component}}?
parameters:
  - name: component
    description: Component name
    required: true
investigation_steps: []
tags: [import-test]
is_public: true
"""
        resp = live_client.post(
            "/api/runbooks/import",
            headers=hw,
            files={"file": ("runbook.yaml", yaml_content, "text/yaml")},
        )
        assert resp.status_code == 201
        assert resp.json()["name"] == "Imported Runbook"
