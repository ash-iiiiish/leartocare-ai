@echo off
rem Sets up and starts LearnToCare AI on http://localhost:8000
cd /d "%~dp0backend"
python -c "import sys; sys.exit(sys.version_info < (3, 11))" || (echo Python 3.11 or newer is required. & pause & exit /b 1)
if not exist .venv python -m venv .venv
.venv\Scripts\python -m pip install -q -r requirements.txt || (pause & exit /b 1)
if not exist .env (copy .env.example .env >nul & echo Created backend\.env - add your GROQ_API_KEY, then run again, or set LLM_PROVIDER=mock.)
echo Open http://localhost:8000  (Ctrl+C to stop)
.venv\Scripts\python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
pause
