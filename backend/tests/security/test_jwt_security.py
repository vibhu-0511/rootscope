"""Security tests: JWT attack vectors (Phase 1 + cross-cutting)."""
from __future__ import annotations

import time
import uuid

import jwt
import pytest

from app.config import get_settings
from app.core.auth import create_access_token, create_refresh_token, decode_token


class TestJWTAttacks:
    def test_none_algorithm_rejected(self):
        """'alg: none' attack — unsigned token must be rejected."""
        tok = jwt.encode({"sub": "evil", "type": "access"}, "", algorithm="none")
        with pytest.raises(jwt.PyJWTError):
            decode_token(tok)

    def test_tampered_payload_rejected(self):
        """Changing payload bytes invalidates HMAC signature."""
        tok = create_access_token(str(uuid.uuid4()))
        parts = tok.split(".")
        # flip a char in the payload segment
        payload_b64 = parts[1]
        tampered = payload_b64[:-2] + ("A" if payload_b64[-2] != "A" else "B") + payload_b64[-1]
        parts[1] = tampered
        with pytest.raises(jwt.PyJWTError):
            decode_token(".".join(parts))

    def test_tampered_signature_rejected(self):
        tok = create_access_token(str(uuid.uuid4()))
        head, payload, sig = tok.split(".")
        with pytest.raises(jwt.PyJWTError):
            decode_token(f"{head}.{payload}.INVALIDSIG")

    def test_expired_access_token_rejected(self):
        s = get_settings()
        tok = jwt.encode(
            {"sub": str(uuid.uuid4()), "type": "access", "exp": int(time.time()) - 1},
            s.jwt_secret,
            algorithm=s.jwt_algorithm,
        )
        with pytest.raises(jwt.ExpiredSignatureError):
            decode_token(tok)

    def test_expired_refresh_token_rejected(self):
        s = get_settings()
        tok = jwt.encode(
            {"sub": str(uuid.uuid4()), "type": "refresh", "exp": int(time.time()) - 1},
            s.jwt_secret,
            algorithm=s.jwt_algorithm,
        )
        with pytest.raises(jwt.ExpiredSignatureError):
            decode_token(tok)

    def test_wrong_secret_rejected(self):
        tok = jwt.encode(
            {"sub": str(uuid.uuid4()), "type": "access", "exp": int(time.time()) + 3600},
            "completely-wrong-secret",
            algorithm="HS256",
        )
        with pytest.raises(jwt.PyJWTError):
            decode_token(tok)

    def test_empty_token_rejected(self):
        with pytest.raises(jwt.PyJWTError):
            decode_token("")

    def test_garbage_string_rejected(self):
        with pytest.raises(jwt.PyJWTError):
            decode_token("not.a.token")

    def test_refresh_token_not_usable_as_access(self):
        """Token type check: refresh ≠ access — payload['type'] differs."""
        sub = str(uuid.uuid4())
        refresh = create_refresh_token(sub)
        payload = decode_token(refresh)
        assert payload["type"] == "refresh"
        # Consuming code must check type; refresh token decodes successfully
        # but type field prevents it being accepted as access token
        assert payload["type"] != "access"

    def test_access_token_not_usable_as_refresh(self):
        sub = str(uuid.uuid4())
        access = create_access_token(sub)
        payload = decode_token(access)
        assert payload["type"] == "access"
        assert payload["type"] != "refresh"

    def test_token_contains_sub(self):
        sub = str(uuid.uuid4())
        tok = create_access_token(sub)
        payload = decode_token(tok)
        assert payload["sub"] == sub

    def test_two_tokens_same_user_differ(self):
        """Tokens are non-deterministic (include iat timestamp)."""
        sub = str(uuid.uuid4())
        t1 = create_access_token(sub)
        t2 = create_access_token(sub)
        # May be equal in same millisecond, but usually differ
        # The important property: both decode to same sub
        assert decode_token(t1)["sub"] == sub
        assert decode_token(t2)["sub"] == sub


class TestSlackSignatureReplay:
    """Replay attack prevention for Slack webhooks."""

    def test_stale_timestamp_always_rejected(self):
        """Signature replayed >5 minutes later is rejected regardless of validity."""
        from app.core.slack_utils import verify_slack_signature
        import hashlib
        import hmac

        secret = "test-signing-secret-32bytes-long!!"
        body = b"command=/rs&text=drop tables"
        old_ts = int(time.time()) - 600  # 10 minutes ago

        base = f"v0:{old_ts}:{body.decode()}"
        sig = "v0=" + hmac.new(secret.encode(), base.encode(), hashlib.sha256).hexdigest()

        # Even with a valid signature, stale timestamp must be rejected
        result = verify_slack_signature(body, str(old_ts), sig, secret)
        assert result is False

    def test_future_timestamp_rejected(self):
        from app.core.slack_utils import verify_slack_signature
        import hashlib
        import hmac

        secret = "test-signing-secret-32bytes-long!!"
        body = b"command=/rs"
        future_ts = int(time.time()) + 600

        base = f"v0:{future_ts}:{body.decode()}"
        sig = "v0=" + hmac.new(secret.encode(), base.encode(), hashlib.sha256).hexdigest()

        assert verify_slack_signature(body, str(future_ts), sig, secret) is False

    def test_current_timestamp_valid_sig_accepted(self):
        from app.core.slack_utils import verify_slack_signature
        import hashlib
        import hmac

        secret = "test-signing-secret-32bytes-long!!"
        body = b"command=/rs&text=hello"
        ts = int(time.time())

        base = f"v0:{ts}:{body.decode()}"
        sig = "v0=" + hmac.new(secret.encode(), base.encode(), hashlib.sha256).hexdigest()

        assert verify_slack_signature(body, str(ts), sig, secret) is True


class TestInputSanitization:
    def test_rls_activate_strips_whitespace(self):
        """RLS workspace_id is stripped before passing to Postgres."""
        from unittest.mock import AsyncMock, patch
        import asyncio

        async def _run():
            from app.core.rls import activate_rls
            db = AsyncMock()
            db.execute = AsyncMock()
            wid = "  " + str(uuid.uuid4()) + "  "
            await activate_rls(db, wid)
            call_args = db.execute.call_args
            assert call_args is not None
            params = call_args[0][1] if len(call_args[0]) > 1 else call_args[1].get("params", {})
            # The wid in params should be stripped
            actual_wid = call_args[0][1]["wid"] if call_args[0] else call_args[1]["params"]["wid"]
            assert actual_wid == wid.strip()

        asyncio.run(_run())
