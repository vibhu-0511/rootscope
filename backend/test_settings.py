import sys, os
sys.path.insert(0, r"C:\Users\Admin\Downloads\projects\rootscope\backend")
os.chdir(r"C:\Users\Admin\Downloads\projects\rootscope\backend")
from app.config import get_settings
s = get_settings()
print("default_llm_provider:", s.default_llm_provider)
print("groq_api_key:", (s.groq_api_key or "")[:15] + "...")
