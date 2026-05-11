import asyncio, sys, os
sys.path.insert(0, r"C:\Users\Admin\Downloads\projects\rootscope\backend")
os.chdir(r"C:\Users\Admin\Downloads\projects\rootscope\backend")
with open(".env") as f:
    for line in f:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ[k.strip()] = v.strip()

print("LLM_PROVIDER:", os.environ.get("DEFAULT_LLM_PROVIDER"))
print("GROQ_KEY:", os.environ.get("GROQ_API_KEY", "")[:15] + "...")

async def main():
    import logging
    logging.basicConfig(level=logging.DEBUG)
    from app.agent.graph import build_agent_graph
    graph = build_agent_graph(db=None, workspace_keys={})
    state = {
        "query": "why is the API gateway failing?",
        "workspace_id": "00000000-0000-0000-0000-000000000001",
        "conversation_history": [],
        "rewritten_queries": [],
        "retrieved_docs": [],
        "reranked_docs": [],
        "draft_response": "",
        "citations": [],
        "final_response": "",
        "faithfulness_ok": True,
        "retry_count": 0,
        "tool_calls_log": [],
    }
    try:
        result = await graph.ainvoke(state)
        print("FINAL:", result.get("final_response", "")[:300])
    except Exception as e:
        import traceback; traceback.print_exc()

asyncio.run(main())
