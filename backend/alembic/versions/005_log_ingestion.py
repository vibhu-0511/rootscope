"""Docker log streams + log entries.

Revision ID: 005_logs
Revises: 004_runbooks
Create Date: 2026-05-01
"""
from __future__ import annotations

from alembic import op

revision = "005_logs"
down_revision = "004_runbooks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE log_streams (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,

            name VARCHAR(100) NOT NULL,
            container_name VARCHAR(255),
            docker_host VARCHAR(255) DEFAULT 'unix:///var/run/docker.sock',

            log_levels JSONB DEFAULT '["ERROR", "WARN"]',
            keyword_filters JSONB DEFAULT '[]',

            retention_hours INTEGER DEFAULT 168,

            is_active BOOLEAN DEFAULT TRUE,
            last_ingested_at TIMESTAMP,
            error_count INTEGER DEFAULT 0,

            created_at TIMESTAMP DEFAULT NOW()
        );
        """
    )
    op.execute(
        "CREATE INDEX idx_log_streams_workspace ON log_streams(workspace_id, is_active);"
    )

    op.execute(
        """
        CREATE TABLE log_entries (
            id BIGSERIAL PRIMARY KEY,
            workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            log_stream_id UUID NOT NULL REFERENCES log_streams(id) ON DELETE CASCADE,

            timestamp TIMESTAMP NOT NULL,
            level VARCHAR(10),
            message TEXT NOT NULL,
            raw_log TEXT,

            embedding vector(1536),

            error_type VARCHAR(100),
            stack_trace TEXT,

            created_at TIMESTAMP DEFAULT NOW()
        );
        """
    )
    op.execute(
        "CREATE INDEX idx_log_entries_workspace_time ON log_entries(workspace_id, timestamp DESC);"
    )
    op.execute(
        """
        CREATE INDEX idx_log_entries_embedding ON log_entries
            USING hnsw (embedding vector_cosine_ops) WITH (m = 16);
        """
    )
    op.execute(
        "CREATE INDEX idx_log_entries_error_type ON log_entries(error_type) "
        "WHERE error_type IS NOT NULL;"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS log_entries CASCADE;")
    op.execute("DROP TABLE IF EXISTS log_streams CASCADE;")
