"""Pure Slack signature verification — no DB/app imports so it's unit-testable."""
from __future__ import annotations

import hashlib
import hmac
import time

SLACK_MAX_AGE_SECONDS = 300  # 5-minute replay window


def verify_slack_signature(
    raw_body: bytes,
    timestamp: str,
    signature: str,
    secret: str,
) -> bool:
    """Constant-time HMAC-SHA256 verification per Slack docs.

    Returns False (not raises) on any failure so callers can return 401 cleanly.
    """
    try:
        ts = int(timestamp)
    except (ValueError, TypeError):
        return False
    if abs(time.time() - ts) > SLACK_MAX_AGE_SECONDS:
        return False

    base = f"v0:{timestamp}:{raw_body.decode('utf-8', errors='replace')}"
    expected = "v0=" + hmac.new(
        secret.encode(), base.encode(), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)
