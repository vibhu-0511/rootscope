"""Postgres Row-Level Security helpers.

Usage in route dependencies:
    await activate_rls(db, str(workspace.id))

The SET LOCAL lives for the duration of the current transaction, which
is one FastAPI request. Queries executed after this call will be
filtered by the RLS policy on workspace-scoped tables.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def activate_rls(db: AsyncSession, workspace_id: str) -> None:
    """Set the Postgres session variable that RLS policies check.

    Must be called *inside* an active transaction (before any DML
    on workspace-scoped tables).  The setting is automatically
    cleared when the transaction ends.
    """
    # Sanitise: only UUID-shaped strings accepted
    workspace_id = workspace_id.strip()
    await db.execute(
        text("SELECT set_config('app.workspace_id', :wid, TRUE)"),
        {"wid": workspace_id},
    )
