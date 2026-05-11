# ADR-0003: LangGraph StateGraph over Plain ReAct

**Status:** Accepted  
**Date:** 2026-05-10

## Context
Plain LangChain ReAct parses tool calls from LLM text output — fragile, high hallucination rate, no state checkpointing.

## Decision
Use **LangGraph StateGraph** with native function calling (structured JSON tool calls). Benefits: typed tool inputs/outputs via Pydantic, cyclic state machine (retry loops), built-in checkpointing for long investigations, parallelisable tool nodes.

## Consequences
+ Structured tool calls → lower hallucination, no text-parsing fragility.  
+ Retry loop for citation validator built into graph edges.  
+ Checkpointing enables resumable investigations across WebSocket reconnects.  
- LangGraph 0.2+ API; smaller community than vanilla LangChain.
