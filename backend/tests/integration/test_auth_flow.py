"""Integration tests: full auth flow against the live backend (Phase 1).

Requires backend running at http://localhost:8000 with demo data seeded.
Uses sync httpx.Client — no async event loop needed for live HTTP tests.
"""
from __future__ import annotations

import uuid
import httpx
import pytest


class TestSignup:
    def test_signup_returns_201_and_user(self, live_client: httpx.Client):
        email = f"new-{uuid.uuid4().hex[:8]}@example.com"
        resp = live_client.post("/api/auth/signup", json={
            "email": email,
            "password": "SecurePass123!",
            "name": "New User",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["user"]["email"] == email
        assert "password" not in data["user"]
        assert "password_hash" not in data["user"]

    def test_signup_sets_access_cookie(self, live_client: httpx.Client):
        resp = live_client.post("/api/auth/signup", json={
            "email": f"cookie-{uuid.uuid4().hex[:8]}@example.com",
            "password": "SecurePass123!",
            "name": "Cookie Tester",
        })
        assert resp.status_code == 201
        assert "access_token" in resp.cookies

    def test_duplicate_email_returns_409(self, live_client: httpx.Client):
        email = f"dup-{uuid.uuid4().hex[:8]}@example.com"
        payload = {"email": email, "password": "SecurePass123!", "name": "Dup"}
        live_client.post("/api/auth/signup", json=payload)
        resp2 = live_client.post("/api/auth/signup", json=payload)
        assert resp2.status_code == 409

    def test_weak_password_returns_422(self, live_client: httpx.Client):
        resp = live_client.post("/api/auth/signup", json={
            "email": f"weak-{uuid.uuid4().hex[:8]}@example.com",
            "password": "123",
            "name": "Weak",
        })
        assert resp.status_code == 422

    def test_invalid_email_returns_422(self, live_client: httpx.Client):
        resp = live_client.post("/api/auth/signup", json={
            "email": "not-an-email",
            "password": "SecurePass123!",
            "name": "Bad Email",
        })
        assert resp.status_code == 422


class TestLogin:
    def test_login_valid_credentials_returns_200(self, live_client: httpx.Client):
        email = f"login-{uuid.uuid4().hex[:8]}@example.com"
        pw = "SecurePass123!"
        live_client.post("/api/auth/signup", json={"email": email, "password": pw, "name": "Login"})
        resp = live_client.post("/api/auth/login", json={"email": email, "password": pw})
        assert resp.status_code == 200

    def test_login_sets_cookies(self, live_client: httpx.Client):
        email = f"lcookie-{uuid.uuid4().hex[:8]}@example.com"
        pw = "SecurePass123!"
        live_client.post("/api/auth/signup", json={"email": email, "password": pw, "name": "C"})
        resp = live_client.post("/api/auth/login", json={"email": email, "password": pw})
        assert "access_token" in resp.cookies

    def test_login_wrong_password_returns_401(self, live_client: httpx.Client):
        email = f"wrongpw-{uuid.uuid4().hex[:8]}@example.com"
        live_client.post("/api/auth/signup", json={
            "email": email, "password": "SecurePass123!", "name": "WP"
        })
        resp = live_client.post("/api/auth/login", json={
            "email": email, "password": "WrongPass999!"
        })
        assert resp.status_code == 401

    def test_login_unknown_email_returns_401(self, live_client: httpx.Client):
        resp = live_client.post("/api/auth/login", json={
            "email": "ghost@nowhere.io", "password": "SecurePass123!"
        })
        assert resp.status_code == 401


class TestMe:
    def test_me_with_valid_token(self, live_client: httpx.Client):
        email = f"me-{uuid.uuid4().hex[:8]}@example.com"
        pw = "SecurePass123!"
        live_client.post("/api/auth/signup", json={"email": email, "password": pw, "name": "Me"})
        login = live_client.post("/api/auth/login", json={"email": email, "password": pw})
        token = login.cookies.get("access_token")
        live_client.cookies.set("access_token", token)
        resp = live_client.get("/api/auth/me")
        assert resp.status_code == 200
        assert resp.json()["email"] == email

    def test_me_without_token_returns_401(self, live_client: httpx.Client):
        resp = live_client.get("/api/auth/me")
        assert resp.status_code == 401

    def test_me_with_invalid_token_returns_401(self, live_client: httpx.Client):
        live_client.cookies.set("access_token", "bad.token.here")
        resp = live_client.get("/api/auth/me")
        assert resp.status_code == 401


class TestLogout:
    def test_logout_returns_204(self, live_client: httpx.Client):
        email = f"logout-{uuid.uuid4().hex[:8]}@example.com"
        pw = "SecurePass123!"
        live_client.post("/api/auth/signup", json={"email": email, "password": pw, "name": "L"})
        login = live_client.post("/api/auth/login", json={"email": email, "password": pw})
        token = login.cookies.get("access_token")
        live_client.cookies.set("access_token", token)
        resp = live_client.post("/api/auth/logout")
        assert resp.status_code == 204


class TestDemoLogin:
    """Quick smoke tests using the pre-seeded demo user."""

    def test_demo_user_can_login(self, live_client: httpx.Client):
        resp = live_client.post("/api/auth/login", json={
            "email": "demo@rootscope.dev",
            "password": "RootScope2025!",
        })
        assert resp.status_code == 200

    def test_demo_user_has_workspace(
        self,
        live_client: httpx.Client,
        auth_headers: dict,
    ):
        resp = live_client.get("/api/workspaces", headers=auth_headers)
        assert resp.status_code == 200
        assert len(resp.json()) >= 1
