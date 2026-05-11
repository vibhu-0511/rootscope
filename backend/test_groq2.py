import asyncio, sys, os
sys.path.insert(0, r"C:\Users\Admin\Downloads\projects\rootscope\backend")
os.chdir(r"C:\Users\Admin\Downloads\projects\rootscope\backend")
with open(".env") as f:
    for line in f:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

async def main():
    from app.providers.llm.groq import GroqProvider
    from app.providers.llm.base import Message
    key = os.environ.get("GROQ_API_KEY", "")
    print(f"Key: {key[:15]}...")
    p = GroqProvider(api_key=key, model="llama-3.3-70b-versatile")
    try:
        resp = await p.complete(
            [
                Message(role="system", content="You are helpful."),
                Message(role="user", content="Say hello in 5 words.")
            ],
            max_tokens=50,
            temperature=0.1
        )
        print("SUCCESS:", resp.content)
    except Exception as e:
        import traceback; traceback.print_exc()

asyncio.run(main())
