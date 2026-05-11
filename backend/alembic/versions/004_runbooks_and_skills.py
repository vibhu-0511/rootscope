"""Runbooks + runbook executions.

Revision ID: 004_runbooks
Revises: 003_feedback
Create Date: 2026-05-01
"""
from __future__ import annotations

from alembic import op

revision = "004_runbooks"
down_revision = "003_feedback"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE runbooks (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            created_by UUID NOT NULL REFERENCES users(id),

            name VARCHAR(255) NOT NULL,
            description TEXT,
            query_template TEXT NOT NULL,
            parameters JSONB DEFAULT '[]',

            investigation_steps JSONB DEFAULT '[]',

            run_count INTEGER DEFAULT 0,
            success_count INTEGER DEFAULT 0,
            avg_helpful_rating FLOAT,

            is_public BOOLEAN DEFAULT TRUE,
            tags JSONB DEFAULT '[]',

            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW()
        );
        """
    )
    op.execute("CREATE INDEX idx_runbooks_workspace ON runbooks(workspace_id);")

    op.execute(
        """
        CREATE TABLE runbook_executions (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            runbook_id UUID NOT NULL REFERENCES runbooks(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id),
            parameters JSONB NOT NULL,
            trace_id UUID REFERENCES query_traces(id),
            rating SMALLINT,
            created_at TIMESTAMP DEFAULT NOW()
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS runbook_executions CASCADE;")
    op.execute("DROP TABLE IF EXISTS runbooks CASCADE;")
