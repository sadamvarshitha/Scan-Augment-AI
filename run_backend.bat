@echo off
setlocal
cd /d "%~dp0backend"
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv || exit /b 1
  .venv\Scripts\python.exe -m pip install -r requirements.txt || exit /b 1
)
if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo Created backend\.env. Set SCANAUGMENT_SECRET_KEY to a random secret of at least 32 characters, then run this script again.
  exit /b 1
)
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
