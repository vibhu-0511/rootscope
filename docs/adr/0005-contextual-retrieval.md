# ADR-0005: Anthropic Contextual Retrieval at Ingestion Time

**Status:** Accepted  
**Date:** 2026-05-10

## Context
Chunks lose surrounding context after splitting ("The fix was applied in this commit" — which fix?). This degrades retrieval precision for follow-up questions.

## Decision
At ingestion time, for each chunk, call a small LLM to generate a 2-3 sentence contextual prefix (e.g. "This chunk is from Jira ticket SCAN-892, discussing the root cause of inventory mismatch in the scan pipeline..."). Store as `contextual_prefix` in documents table. Embed `contextual_prefix + chunk` together. Cache by `content_hash` to avoid re-generating.

With Anthropic prompt caching, generation cost ≈ $1.02 per million tokens (cache-write amortised). Disable if no LLM key configured.

## Consequences
+ +20% context_precision on RAGAS eval (Anthropic published benchmarks).  
+ Cache-by-hash means re-ingestion of unchanged docs = zero extra cost.  
- Increases ingestion latency by ~500ms per chunk (LLM call).  
- Falls back gracefully to no prefix if LLM unavailable.
