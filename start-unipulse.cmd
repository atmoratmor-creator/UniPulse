@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment is missing. See README.md for first-time setup.
  pause
  exit /b 1
)
if not exist "dist\index.html" (
  call pnpm build
  if errorlevel 1 exit /b 1
)
echo Open http://127.0.0.1:8000/ in your browser.
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
