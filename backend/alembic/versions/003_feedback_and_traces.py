"""Query traces, feedback, document feedback signals.

Revision ID: 003_feedback
Revises: 002_conversations
Create Date: 2026-05-01
"""
from __future__ import annotations

from alembic import op

revision = "003_feedback"
down_revision = "002_conversations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE query_traces (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            conversation_id UUID REFERENCES conversations(id) ON DELETE SET NULL,
            message_id UUID REFERENCES messages(id) ON DELETE SET NULL,
            user_id UUID REFERENCES users(id),

            query_text TEXT NOT NULL,
            final_response TEXT,

            total_latency_ms INTEGER,
            llm_tokens_input INTEGER,
            llm_tokens_output INTEGER,
            estimated_cost_usd DECIMAL(10,6),
            cache_hit BOOLEAN DEFAULT FALSE,

            steps JSONB NOT NULL DEFAULT '[]',

            created_at TIMESTAMP DEFAULT NOW()
        );
        """
    )
    op.execute(
        "CREATE INDEX idx_traces_workspace ON query_traces(workspace_id, created_at DESC);"
    )
    op.execute("CREATE INDEX idx_traces_message ON query_traces(message_id);")

    op.execute(
        """
        CREATE TABLE feedback (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            message_id UUID NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id),
            rating SMALLINT NOT NULL,
            comment TEXT,
            created_at TIMESTAMP DEFAULT NOW()
        );
        """
    )
    op.execute("CREATE UNIQUE INDEX idx_feedback_unique ON feedback(message_id, user_id);")

    op.execute(
        """
        CREATE TABLE document_feedback_signals (
            id SERIAL PRIMARY KEY,
            document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            feedback_id UUID NOT NULL REFERENCES feedback(id) ON DELETE CASCADE,
            signal FLOAT NOT NULL,
            created_at TIMESTAMP DEFAULT NOW()
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS document_feedback_signals CASCADE;")
    op.execute("DROP TABLE IF EXISTS feedback CASCADE;")
    op.execute("DROP TABLE IF EXISTS query_traces CASCADE;")
