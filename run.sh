#!/usr/bin/env sh
# Sets up and starts LearnToCare AI on http://localhost:8000
set -e
cd "$(dirname "$0")/backend"
PYTHON="${PYTHON:-python3}"
"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || {
  echo "Python 3.11 or newer is required. Set PYTHON=/path/to/python3.11"; exit 1; }
[ -d .venv ] || "$PYTHON" -m venv .venv
.venv/bin/python -m pip install -q -r requirements.txt
[ -f .env ] || { cp .env.example .env; echo "Created backend/.env - add your GROQ_API_KEY, then run again (or set LLM_PROVIDER=mock)."; }
echo "Open http://localhost:8000  (Ctrl+C to stop)"
exec .venv/bin/python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
