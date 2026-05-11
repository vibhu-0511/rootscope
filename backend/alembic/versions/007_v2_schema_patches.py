"""v2 schema patches: TIMESTAMPTZ, 1024-dim vectors, sparse embeddings,
contextual retrieval columns, provider settings, RLS policies.

Revision ID: 007_v2_patches
Revises: 006_evaluation
Create Date: 2026-05-10
"""
from __future__ import annotations

from alembic import op

revision = "007_v2_patches"
down_revision = "006_evaluation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── workspaces ─────────────────────────────────────────────────────────
    op.execute(
        """
        ALTER TABLE workspaces
            ALTER COLUMN created_at TYPE TIMESTAMPTZ
                USING created_at AT TIME ZONE 'UTC',
            ALTER COLUMN updated_at TYPE TIMESTAMPTZ
                USING updated_at AT TIME ZONE 'UTC',
            ADD COLUMN IF NOT EXISTS llm_provider VARCHAR(50) DEFAULT 'ollama',
            ADD COLUMN IF NOT EXISTS embedding_provider VARCHAR(50) DEFAULT 'bge_m3',
            ADD COLUMN IF NOT EXISTS reranker_provider VARCHAR(50) DEFAULT 'bge_reranker',
            ADD COLUMN IF NOT EXISTS embedding_dim INTEGER DEFAULT 1024,
            ADD COLUMN IF NOT EXISTS llm_api_key_encrypted TEXT,
            ADD COLUMN IF NOT EXISTS embedding_api_key_encrypted TEXT;
        """
    )

    # ── users ──────────────────────────────────────────────────────────────
    op.execute(
        """
        ALTER TABLE users
            ALTER COLUMN created_at TYPE TIMESTAMPTZ
                USING created_at AT TIME ZONE 'UTC',
            ADD COLUMN IF NOT EXISTS oauth_provider VARCHAR(20),
            ADD COLUMN IF NOT EXISTS oauth_sub VARCHAR(255),
            ADD COLUMN IF NOT EXISTS avatar_url TEXT;
        """
    )
    # Partial unique: only enforce uniqueness when oauth_provider is set
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_users_oauth
            ON users(oauth_provider, oauth_sub)
            WHERE oauth_provider IS NOT NULL;
        """
    )

    # ── workspace_members ──────────────────────────────────────────────────
    op.execute(
        """
        ALTER TABLE workspace_members
            ALTER COLUMN created_at TYPE TIMESTAMPTZ
                USING created_at AT TIME ZONE 'UTC';
        """
    )

    # ── data_sources ───────────────────────────────────────────────────────
    op.execute(
        """
        ALTER TABLE data_sources
            ALTER COLUMN created_at TYPE TIMESTAMPTZ
                USING created_at AT TIME ZONE 'UTC',
            ALTER COLUMN updated_at TYPE TIMESTAMPTZ
                USING updated_at AT TIME ZONE 'UTC',
            ALTER COLUMN last_sync_at TYPE TIMESTAMPTZ
                USING last_sync_at AT TIME ZONE 'UTC';
        """
    )

    # ── documents: drop old 1536-dim vector, add 1024-dim + new cols ───────
    # Drop HNSW index first (can't ALTER TYPE with index in place)
    op.execute("DROP INDEX IF EXISTS idx_documents_embedding;")
    op.execute(
        """
        ALTER TABLE documents
            DROP COLUMN IF EXISTS embedding,
            ADD COLUMN embedding vector(1024),
            ADD COLUMN IF NOT EXISTS sparse_embedding JSONB,
            ADD COLUMN IF NOT EXISTS contextual_prefix TEXT,
            ADD COLUMN IF NOT EXISTS parent_id UUID
                REFERENCES documents(id) ON DELETE SET NULL,
            ADD COLUMN IF NOT EXISTS chunk_tokens INTEGER DEFAULT 0,
            ALTER COLUMN ingested_at TYPE TIMESTAMPTZ
                USING ingested_at AT TIME ZONE 'UTC',
            ALTER COLUMN source_updated_at TYPE TIMESTAMPTZ
                USING source_updated_at AT TIME ZONE 'UTC',
            ALTER COLUMN embedding_model SET DEFAULT 'BAAI/bge-m3';
        """
    )
    # Rebuild HNSW index for 1024-dim cosine
    op.execute(
        """
        CREATE INDEX idx_documents_embedding ON documents
            USING hnsw (embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 200);
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_documents_parent ON documents(parent_id)
            WHERE parent_id IS NOT NULL;
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_documents_sparse ON documents
            USING GIN(sparse_embedding)
            WHERE sparse_embedding IS NOT NULL;
        """
    )

    # ── query_traces ────────────────────────────────────────────────────────
    op.execute(
        """
        ALTER TABLE query_traces
            ALTER COLUMN created_at TYPE TIMESTAMPTZ
                USING created_at AT TIME ZONE 'UTC',
            ADD COLUMN IF NOT EXISTS llm_tokens_cached INTEGER DEFAULT 0,
            ADD COLUMN IF NOT EXISTS faithfulness_score FLOAT,
            ADD COLUMN IF NOT EXISTS citation_count INTEGER DEFAULT 0,
            ADD COLUMN IF NOT EXISTS langfuse_trace_id VARCHAR(100);
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_traces_langfuse
            ON query_traces(langfuse_trace_id)
            WHERE langfuse_trace_id IS NOT NULL;
        """
    )

    # ── evaluation_runs ────────────────────────────────────────────────────
    op.execute(
        """
        ALTER TABLE evaluation_runs
            ALTER COLUMN created_at TYPE TIMESTAMPTZ
                USING created_at AT TIME ZONE 'UTC';
        """
    )

    # ── Row-Level Security ─────────────────────────────────────────────────
    # Policy logic: allow access when app.workspace_id matches OR when the
    # session variable is not set (migration / admin context).
    # FORCE ROW LEVEL SECURITY ensures the policy applies even to the table owner.

    for table in ("data_sources", "documents", "query_traces", "feedback"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_policies
                    WHERE tablename = '{table}' AND policyname = 'workspace_isolation'
                ) THEN
                    CREATE POLICY workspace_isolation ON {table}
                        USING (
                            current_setting('app.workspace_id', TRUE) IS NULL
                            OR workspace_id = current_setting('app.workspace_id', TRUE)::UUID
                        );
                END IF;
            END
            $$;
            """
        )


def downgrade() -> None:
    # Remove RLS
    for table in ("data_sources", "documents", "query_traces", "feedback"):
        op.execute(f"DROP POLICY IF EXISTS workspace_isolation ON {table};")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;")

    # Drop added indexes
    op.execute("DROP INDEX IF EXISTS idx_traces_langfuse;")
    op.execute("DROP INDEX IF EXISTS idx_documents_sparse;")
    op.execute("DROP INDEX IF EXISTS idx_documents_parent;")
    op.execute("DROP INDEX IF EXISTS idx_users_oauth;")

    # Restore documents embedding column (1536-dim, original)
    op.execute("DROP INDEX IF EXISTS idx_documents_embedding;")
    op.execute(
        """
        ALTER TABLE documents
            DROP COLUMN IF EXISTS embedding,
            DROP COLUMN IF EXISTS sparse_embedding,
            DROP COLUMN IF EXISTS contextual_prefix,
            DROP COLUMN IF EXISTS parent_id,
            DROP COLUMN IF EXISTS chunk_tokens,
            ADD COLUMN embedding vector(1536);
        """
    )
    op.execute(
        """
        CREATE INDEX idx_documents_embedding ON documents
            USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 200);
        """
    )

    # Remove workspace provider columns
    op.execute(
        """
        ALTER TABLE workspaces
            DROP COLUMN IF EXISTS llm_provider,
            DROP COLUMN IF EXISTS embedding_provider,
            DROP COLUMN IF EXISTS reranker_provider,
            DROP COLUMN IF EXISTS embedding_dim,
            DROP COLUMN IF EXISTS llm_api_key_encrypted,
            DROP COLUMN IF EXISTS embedding_api_key_encrypted;
        """
    )

    # Remove user oauth columns
    op.execute(
        """
        ALTER TABLE users
            DROP COLUMN IF EXISTS oauth_provider,
            DROP COLUMN IF EXISTS oauth_sub,
            DROP COLUMN IF EXISTS avatar_url;
        """
    )

    # Remove query_traces v2 columns
    op.execute(
        """
        ALTER TABLE query_traces
            DROP COLUMN IF EXISTS llm_tokens_cached,
            DROP COLUMN IF EXISTS faithfulness_score,
            DROP COLUMN IF EXISTS citation_count,
            DROP COLUMN IF EXISTS langfuse_trace_id;
        """
    )
