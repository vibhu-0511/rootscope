# ADR-0004: Postgres Row-Level Security for Tenant Isolation

**Status:** Accepted  
**Date:** 2026-05-10

## Context
App-layer `WHERE workspace_id = $1` is single-layer defense. A bug (missing filter, SQL injection, LangGraph tool call) could expose cross-tenant data.

## Decision
Enable Postgres RLS on every workspace-scoped table (migration 007). Policy: `USING (workspace_id::text = current_setting('app.workspace_id', true))`. Per-request middleware calls `SET LOCAL app.workspace_id = '...'` within each transaction. Dedicated DB role `rootscope_app` runs without `BYPASSRLS`.

## Consequences
+ Cross-tenant leak impossible at DB layer even with app bugs.  
+ Zero performance overhead (index scan still uses workspace_id index).  
- Must `SET LOCAL` at start of every transaction; forgetting = queries return empty (safe-fail).  
- Integration tests must verify RLS blocks direct SQL cross-tenant attempts.
