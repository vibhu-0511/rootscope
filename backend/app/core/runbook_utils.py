"""Pure runbook parameter substitution — no DB/app imports so it's unit-testable."""
from __future__ import annotations

import re

PARAM_RE = re.compile(r"\{\{(\w+)\}\}")


def substitute(template: str, params: dict[str, str]) -> str:
    """Replace {{param_name}} placeholders with provided values.

    Missing params are left as-is ({{name}} visible in output).
    """
    def _replace(m: re.Match) -> str:
        return params.get(m.group(1), m.group(0))

    return PARAM_RE.sub(_replace, template)
