"""Evaluation runs + issue clusters.

Revision ID: 006_evaluation
Revises: 005_logs
Create Date: 2026-05-01
"""
from __future__ import annotations

from alembic import op

revision = "006_evaluation"
down_revision = "005_logs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE evaluation_runs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,

            eval_dataset_version VARCHAR(50),
            total_queries INTEGER,

            recall_at_1 FLOAT,
            recall_at_5 FLOAT,
            recall_at_10 FLOAT,
            mrr FLOAT,
            avg_faithfulness FLOAT,

            chunk_size INTEGER,
            embedding_model VARCHAR(50),
            use_reranker BOOLEAN,

            detailed_results JSONB,

            created_at TIMESTAMP DEFAULT NOW()
        );
        """
    )
    op.execute(
        "CREATE INDEX idx_eval_runs_workspace ON evaluation_runs(workspace_id, created_at DESC);"
    )

    op.execute(
        """
        CREATE TABLE issue_clusters (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,

            cluster_label VARCHAR(255),
            representative_doc_id UUID REFERENCES documents(id),
            member_count INTEGER,
            avg_similarity FLOAT,

            last_updated TIMESTAMP DEFAULT NOW()
        );
        """
    )

    op.execute(
        """
        CREATE TABLE issue_cluster_members (
            cluster_id UUID NOT NULL REFERENCES issue_clusters(id) ON DELETE CASCADE,
            document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            similarity_to_centroid FLOAT,
            PRIMARY KEY (cluster_id, document_id)
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS issue_cluster_members CASCADE;")
    op.execute("DROP TABLE IF EXISTS issue_clusters CASCADE;")
    op.execute("DROP TABLE IF EXISTS evaluation_runs CASCADE;")
