"""
Add Jira + Confluence as data sources in RootScope, then seed known documents.
Run: python -m scripts.add_datasources --token <ATLASSIAN_API_TOKEN>
"""
from __future__ import annotations

import argparse
import asyncio
import sys

import httpx

BASE = "http://localhost:8002"
EMAIL = "demo@rootscope.dev"
PASSWORD = "RootScope2025!"

ATLASSIAN_BASE = "https://vibhanshudutt0511.atlassian.net"
ATLASSIAN_EMAIL = "vibhanshu.dutt.0511@gmail.com"
JIRA_PROJECT = "KAN"
CONFLUENCE_SPACE = "SD"


async def main(api_token: str) -> None:
    async with httpx.AsyncClient(base_url=BASE, timeout=30) as client:

        # 1. Login
        r = await client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD})
        r.raise_for_status()
        print("[OK] Logged in as", EMAIL)

        # 2. Get workspace
        r = await client.get("/api/workspaces")
        r.raise_for_status()
        workspaces = r.json()
        if not workspaces:
            print("[ERR] No workspaces found. Run seed_demo.py first.")
            sys.exit(1)
        workspace = workspaces[0]
        workspace_id = workspace["id"]
        print(f"[OK] Workspace: {workspace['name']} (id={workspace_id})")

        headers = {"X-Workspace-Id": workspace_id}

        # 3. List existing sources to avoid duplicates
        r = await client.get("/api/data-sources", headers=headers)
        existing = r.json() if r.status_code == 200 else []
        existing_types = {s["source_type"] for s in existing}
        print(f"[INFO] Existing data sources: {existing_types or 'none'}")

        jira_ds_id = None
        conf_ds_id = None

        # 4. Create Jira data source
        if "jira" not in existing_types:
            payload = {
                "source_type": "jira",
                "name": "NexaStack Jira (KAN)",
                "config": {
                    "base_url": ATLASSIAN_BASE,
                    "project_key": JIRA_PROJECT,
                },
                "credentials": {
                    "username": ATLASSIAN_EMAIL,
                    "token": api_token,
                },
            }
            r = await client.post("/api/data-sources", json=payload, headers=headers)
            if r.status_code in (200, 201):
                jira_ds_id = r.json()["id"]
                print(f"[OK] Jira data source created: {jira_ds_id}")
            else:
                print(f"[ERR] Jira create failed: {r.status_code} - {r.text}")
        else:
            jira_ds_id = next(s["id"] for s in existing if s["source_type"] == "jira")
            print(f"[INFO] Jira data source already exists: {jira_ds_id}")
            # Update token
            r = await client.patch(
                f"/api/data-sources/{jira_ds_id}",
                json={"credentials": {"username": ATLASSIAN_EMAIL, "token": api_token}},
                headers=headers,
            )
            if r.status_code == 200:
                print("[OK] Jira credentials updated")

        # 5. Create Confluence data source
        if "confluence" not in existing_types:
            payload = {
                "source_type": "confluence",
                "name": "NexaStack Confluence (SD)",
                "config": {
                    "base_url": ATLASSIAN_BASE,
                    "space_key": CONFLUENCE_SPACE,
                },
                "credentials": {
                    "username": ATLASSIAN_EMAIL,
                    "token": api_token,
                },
            }
            r = await client.post("/api/data-sources", json=payload, headers=headers)
            if r.status_code in (200, 201):
                conf_ds_id = r.json()["id"]
                print(f"[OK] Confluence data source created: {conf_ds_id}")
            else:
                print(f"[ERR] Confluence create failed: {r.status_code} - {r.text}")
        else:
            conf_ds_id = next(s["id"] for s in existing if s["source_type"] == "confluence")
            print(f"[INFO] Confluence data source already exists: {conf_ds_id}")
            r = await client.patch(
                f"/api/data-sources/{conf_ds_id}",
                json={"credentials": {"username": ATLASSIAN_EMAIL, "token": api_token}},
                headers=headers,
            )
            if r.status_code == 200:
                print("[OK] Confluence credentials updated")

        # 6. Test connections
        if jira_ds_id:
            r = await client.post(
                f"/api/data-sources/{jira_ds_id}/test",
                headers=headers,
            )
            result = r.json() if r.status_code == 200 else {"ok": False, "message": r.text}
            status = "PASS" if result.get("ok") else "FAIL"
            print(f"[{status}] Jira connection test: {result.get('message', '')}")

        if conf_ds_id:
            r = await client.post(
                f"/api/data-sources/{conf_ds_id}/test",
                headers=headers,
            )
            result = r.json() if r.status_code == 200 else {"ok": False, "message": r.text}
            status = "PASS" if result.get("ok") else "FAIL"
            print(f"[{status}] Confluence connection test: {result.get('message', '')}")

        # 7. Trigger sync for both
        for ds_id, label in [(jira_ds_id, "Jira"), (conf_ds_id, "Confluence")]:
            if ds_id:
                r = await client.post(f"/api/data-sources/{ds_id}/sync", headers=headers)
                if r.status_code in (200, 202):
                    print(f"[OK] {label} sync triggered -> {r.json()}")
                else:
                    print(f"[WARN] {label} sync trigger: {r.status_code} {r.text}")

        print("\n--- DONE ---")
        print(f"workspace_id : {workspace_id}")
        print(f"jira_ds_id   : {jira_ds_id}")
        print(f"conf_ds_id   : {conf_ds_id}")
        print("\nSync is running in Celery background worker.")
        print("Check: GET /api/data-sources (last_sync_status field)")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Add Jira+Confluence to RootScope")
    parser.add_argument(
        "--token",
        required=True,
        help="Atlassian API token from https://id.atlassian.com/manage-profile/security/api-tokens",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    asyncio.run(main(args.token))
