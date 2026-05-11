# Copy this file and fill in your own values, or set env vars before running.
# Never commit real API keys.

$env:DEFAULT_LLM_PROVIDER = 'groq'
$env:GROQ_API_KEY = 'your-groq-api-key-here'   # get free key at console.groq.com
$env:KMP_DUPLICATE_LIB_OK = 'TRUE'              # Windows: prevent pyarrow/PyTorch DLL conflict
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
$env:TOKENIZERS_PARALLELISM = 'false'

# Adjust path to your Python install
$uvicorn = 'uvicorn'   # or full path: 'C:\...\Scripts\uvicorn.exe'
Set-Location (Split-Path -Parent $MyInvocation.MyCommand.Path)
& $uvicorn app.main:app --host 0.0.0.0 --port 8002 --log-level info
