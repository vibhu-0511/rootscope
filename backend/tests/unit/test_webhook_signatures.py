"""Unit tests: HMAC-SHA256 webhook signature verification (Phase 10 + 17)."""
from __future__ import annotations

import hashlib
import hmac
import time

import pytest

from app.core.slack_utils import verify_slack_signature as _verify_slack_signature


class TestSlackSignature:
    SECRET = "test-slack-signing-secret"

    def _sign(self, body: bytes, ts: int) -> str:
        base = f"v0:{ts}:{body.decode()}"
        return "v0=" + hmac.new(
            self.SECRET.encode(), base.encode(), hashlib.sha256
        ).hexdigest()

    def test_valid_signature_passes(self):
        body = b"command=/rs&text=hi"
        ts = int(time.time())
        sig = self._sign(body, ts)
        assert _verify_slack_signature(body, str(ts), sig, self.SECRET) is True

    def test_invalid_signature_fails(self):
        body = b"command=/rs"
        ts = int(time.time())
        assert _verify_slack_signature(body, str(ts), "v0=deadbeef", self.SECRET) is False

    def test_stale_timestamp_rejected(self):
        body = b"x"
        old_ts = int(time.time()) - 600  # 10 min old
        sig = self._sign(body, old_ts)
        assert _verify_slack_signature(body, str(old_ts), sig, self.SECRET) is False

    def test_future_timestamp_rejected(self):
        body = b"x"
        future_ts = int(time.time()) + 600
        sig = self._sign(body, future_ts)
        assert _verify_slack_signature(body, str(future_ts), sig, self.SECRET) is False

    def test_non_numeric_timestamp_rejected(self):
        body = b"x"
        assert _verify_slack_signature(body, "not-a-number", "v0=00", self.SECRET) is False

    def test_wrong_secret_fails(self):
        body = b"x"
        ts = int(time.time())
        sig_with_wrong = "v0=" + hmac.new(
            b"different-secret", f"v0:{ts}:x".encode(), hashlib.sha256
        ).hexdigest()
        assert _verify_slack_signature(body, str(ts), sig_with_wrong, self.SECRET) is False

    def test_body_modification_breaks_signature(self):
        body = b"command=/rs"
        ts = int(time.time())
        sig = self._sign(body, ts)
        # modify body
        assert _verify_slack_signature(b"command=/HACKED", str(ts), sig, self.SECRET) is False
