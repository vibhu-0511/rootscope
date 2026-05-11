"""Unit tests: argon2id password hashing + JWT lifecycle (Phase 1)."""
from __future__ import annotations

import time
import uuid

import jwt
import pytest

from app.core.auth import (
    create_access_token,
    create_refresh_token,
    decode_token,
)
from app.core.auth import hash_password, verify_password


class TestPasswordHashing:
    def test_hash_returns_argon2_format(self):
        h = hash_password("hunter2")
        assert h.startswith("$argon2id$")
        assert len(h) > 60

    def test_hash_is_unique_per_call(self):
        # argon2 uses random salt — two hashes of same password must differ
        h1 = hash_password("same-password")
        h2 = hash_password("same-password")
        assert h1 != h2

    def test_verify_correct_password(self):
        h = hash_password("correct-horse-battery")
        assert verify_password("correct-horse-battery", h) is True

    def test_verify_wrong_password(self):
        h = hash_password("correct-horse-battery")
        assert verify_password("wrong", h) is False

    def test_verify_empty_password_rejected(self):
        h = hash_password("real")
        assert verify_password("", h) is False

    def test_verify_garbage_hash_returns_false(self):
        # corrupt hash should not raise — should return False
        assert verify_password("anything", "$argon2id$invalid") is False

    @pytest.mark.parametrize("pw", [
        "🔑emoji-pass",                 # unicode
        "  spaces  ",                   # leading/trailing whitespace preserved
        "a" * 1000,                     # very long
        "x",                             # very short
    ])
    def test_unicode_and_extreme_lengths(self, pw):
        h = hash_password(pw)
        assert verify_password(pw, h) is True


class TestJWT:
    def test_access_token_round_trip(self):
        sub = str(uuid.uuid4())
        tok = create_access_token(sub)
        payload = decode_token(tok)
        assert payload["sub"] == sub
        assert payload["type"] == "access"

    def test_refresh_token_marked_correctly(self):
        sub = str(uuid.uuid4())
        tok = create_refresh_token(sub)
        payload = decode_token(tok)
        assert payload["type"] == "refresh"

    def test_access_and_refresh_distinct(self):
        sub = str(uuid.uuid4())
        a = create_access_token(sub)
        r = create_refresh_token(sub)
        assert a != r

    def test_expired_token_raises(self):
        from app.config import get_settings
        s = get_settings()
        # craft an already-expired token
        exp = int(time.time()) - 60
        tok = jwt.encode(
            {"sub": "u", "type": "access", "exp": exp},
            s.jwt_secret,
            algorithm=s.jwt_algorithm,
        )
        with pytest.raises(jwt.ExpiredSignatureError):
            decode_token(tok)

    def test_tampered_signature_rejected(self):
        tok = create_access_token("user-id")
        tampered = tok[:-4] + "XXXX"
        with pytest.raises(jwt.PyJWTError):
            decode_token(tampered)

    def test_wrong_algorithm_rejected(self):
        # token signed with HS256 should not validate if expected RS256 — not enforced here
        # but ensure we reject 'none' algo attacks
        tok = jwt.encode({"sub": "u", "type": "access"}, "", algorithm="none")
        with pytest.raises(jwt.PyJWTError):
            decode_token(tok)
