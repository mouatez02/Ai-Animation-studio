@echo off
setlocal
cd /d "%~dp0"
title AI Animation Agent

if not exist ".venv\Scripts\activate.bat" (
  echo Project environment is not installed.
  echo Double-click setup.bat first.
  pause
  exit /b 1
)

call ".venv\Scripts\activate.bat"
echo Starting AI Animation Agent API...
echo Keep this window open while using the application.
echo API documentation: http://127.0.0.1:8000/docs
echo Capability status: http://127.0.0.1:8000/api/v1/capabilities
echo.
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
pause
