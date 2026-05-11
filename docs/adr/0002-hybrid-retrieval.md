# ADR-0002: Hybrid Retrieval (Dense + Sparse + Reranker)

**Status:** Accepted  
**Date:** 2026-05-10

## Context
Pure vector search misses exact keyword matches (stack trace class names, ticket IDs). Pure BM25 misses semantic synonyms. Neither alone meets the Recall@5 > 0.85 target.

## Decision
Three-stage retrieval:
1. **Recall stage:** BGE-M3 dense (pgvector HNSW) + BM25 sparse (OpenSearch) fused via Reciprocal Rank Fusion (k=60) → top 50.
2. **Optional ColBERT:** BGE-M3 multi-vector late interaction on top 50 → top 30.
3. **Precision stage:** BGE-reranker-v2-m3 cross-encoder → top 10 returned to LLM.

Query-side: HyDE + multi-query rewriting toggle per workspace. Parent-child retrieval: embed small chunks (256 tok), retrieve parent (1024 tok) for LLM context.

## Consequences
+ +15-25% Recall@5 vs vector-only baseline (RAGAS verified).  
+ Free stack (BGE-M3 + BGE-reranker local) achieves same quality as paid.  
- Reranker adds ~200ms latency on CPU.  
- OpenSearch required for BM25; ElasticSearch dropped (license complexity).
