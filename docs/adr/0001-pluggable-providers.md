# ADR-0001: Pluggable LLM/Embedding/Reranker Provider Abstraction

**Status:** Accepted  
**Date:** 2026-05-10

## Context
RootScope must work for teams with zero budget (free Ollama stack) and for enterprises willing to pay for higher quality (Anthropic/OpenAI). Hard-coding any one provider creates vendor lock-in and excludes budget users.

## Decision
All LLM, embedding, and reranker calls go through `LLMProvider`, `EmbeddingProvider`, `RerankerProvider` ABCs. Concrete implementations live in `app/providers/`. Provider resolved per-workspace via `factory.get_*_provider()` with a 3-tier fallback: requested → free hosted (Groq) → local Ollama/BGE-M3.

## Consequences
+ Adding a new provider = one new class, no other changes.  
+ Free stack works with zero API keys configured.  
+ Paid providers (Anthropic prompt caching) give 90% cost reduction on repeat queries.  
- Extra indirection vs direct SDK calls.  
- Local BGE-M3 download ~1.1 GB on first run; Ollama needs GPU/CPU headroom.
