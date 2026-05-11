"""Initial schema: workspaces, users, data_sources, documents, sync_state.

Revision ID: 001_initial
Revises:
Create Date: 2026-05-01
"""
from __future__ import annotations

from alembic import op

revision = "001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector;")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
    op.execute('CREATE EXTENSION IF NOT EXISTS "pgcrypto";')

    op.execute(
        """
        CREATE TABLE workspaces (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            name VARCHAR(100) NOT NULL,
            slug VARCHAR(100) NOT NULL UNIQUE,
            owner_email VARCHAR(255) NOT NULL,
            openai_api_key_encrypted TEXT,
            settings JSONB DEFAULT '{}',
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW()
        );
        """
    )

    op.execute(
        """
        CREATE TABLE users (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            email VARCHAR(255) NOT NULL UNIQUE,
            password_hash VARCHAR(255),
            name VARCHAR(255),
            created_at TIMESTAMP DEFAULT NOW()
        );
        """
    )

    op.execute(
        """
        CREATE TABLE workspace_members (
            workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role VARCHAR(20) NOT NULL DEFAULT 'MEMBER',
            created_at TIMESTAMP DEFAULT NOW(),
            PRIMARY KEY (workspace_id, user_id)
        );
        """
    )

    op.execute(
        """
        CREATE TABLE data_sources (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            source_type VARCHAR(20) NOT NULL,
            name VARCHAR(100) NOT NULL,
            config JSONB NOT NULL,
            credentials_encrypted TEXT NOT NULL,
            webhook_secret VARCHAR(64),
            is_active BOOLEAN DEFAULT TRUE,
            last_sync_at TIMESTAMP,
            last_sync_status VARCHAR(20),
            error_message TEXT,
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW()
        );
        """
    )
    op.execute("CREATE INDEX idx_data_sources_workspace ON data_sources(workspace_id);")

    op.execute(
        """
        CREATE TABLE documents (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            data_source_id UUID NOT NULL REFERENCES data_sources(id) ON DELETE CASCADE,

            content TEXT NOT NULL,
            embedding vector(1536),

            source_type VARCHAR(20) NOT NULL,
            source_id VARCHAR(200) NOT NULL,
            source_url TEXT,
            title VARCHAR(500),

            metadata JSONB NOT NULL DEFAULT '{}',
            content_hash VARCHAR(64) NOT NULL,

            chunk_index INTEGER DEFAULT 0,
            total_chunks INTEGER DEFAULT 1,

            boost_score FLOAT DEFAULT 1.0,

            source_updated_at TIMESTAMP,
            ingested_at TIMESTAMP DEFAULT NOW(),
            embedding_model VARCHAR(50) DEFAULT 'text-embedding-ada-002'
        );
        """
    )
    op.execute(
        """
        CREATE INDEX idx_documents_embedding ON documents
            USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 200);
        """
    )
    op.execute("CREATE INDEX idx_documents_workspace ON documents(workspace_id);")
    op.execute("CREATE INDEX idx_documents_source ON documents(workspace_id, source_type);")
    op.execute("CREATE INDEX idx_documents_source_id ON documents(workspace_id, source_id);")
    op.execute("CREATE INDEX idx_documents_content_hash ON documents(content_hash);")
    op.execute("CREATE INDEX idx_documents_metadata ON documents USING GIN(metadata);")
    op.execute(
        "CREATE UNIQUE INDEX idx_documents_unique_hash ON documents(workspace_id, content_hash);"
    )

    op.execute(
        """
        CREATE TABLE sync_state (
            id SERIAL PRIMARY KEY,
            data_source_id UUID NOT NULL REFERENCES data_sources(id) ON DELETE CASCADE UNIQUE,
            last_synced_at TIMESTAMP,
            last_sync_status VARCHAR(20),
            documents_synced INTEGER DEFAULT 0,
            last_cursor TEXT,
            error_message TEXT
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS sync_state CASCADE;")
    op.execute("DROP TABLE IF EXISTS documents CASCADE;")
    op.execute("DROP TABLE IF EXISTS data_sources CASCADE;")
    op.execute("DROP TABLE IF EXISTS workspace_members CASCADE;")
    op.execute("DROP TABLE IF EXISTS users CASCADE;")
    op.execute("DROP TABLE IF EXISTS workspaces CASCADE;")
