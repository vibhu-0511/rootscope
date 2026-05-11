"""Unit tests: {{param}} substitution in runbook templates (Phase 11)."""
from __future__ import annotations

import pytest

from app.core.runbook_utils import substitute as _substitute, PARAM_RE as _PARAM_RE


class TestParamSubstitution:
    def test_simple_substitution(self):
        out = _substitute("Why is {{service}} down?", {"service": "api"})
        assert out == "Why is api down?"

    def test_multiple_params(self):
        out = _substitute(
            "{{service}} returned {{code}}",
            {"service": "api", "code": "503"},
        )
        assert out == "api returned 503"

    def test_repeated_param(self):
        out = _substitute("{{x}} and {{x}}", {"x": "y"})
        assert out == "y and y"

    def test_missing_param_left_as_placeholder(self):
        # When a param has no value, leave the literal {{name}} so it's visible
        out = _substitute("{{a}} {{b}}", {"a": "1"})
        assert out == "1 {{b}}"

    def test_no_params_passthrough(self):
        assert _substitute("plain text", {}) == "plain text"

    def test_extra_params_ignored(self):
        out = _substitute("Hello {{name}}", {"name": "Bob", "extra": "ignored"})
        assert out == "Hello Bob"

    def test_param_with_special_chars(self):
        out = _substitute("{{q}}", {"q": "a $1 \\n value"})
        assert out == "a $1 \\n value"

    def test_regex_extracts_all_placeholders(self):
        names = _PARAM_RE.findall("{{a}} {{b}} {{a}}")
        assert names == ["a", "b", "a"]

    def test_invalid_placeholder_syntax_left_intact(self):
        # Single brace shouldn't match
        assert _substitute("{not_a_param}", {"not_a_param": "x"}) == "{not_a_param}"

    def test_empty_param_value(self):
        out = _substitute("[{{x}}]", {"x": ""})
        assert out == "[]"
