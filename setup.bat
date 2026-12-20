@echo off
setlocal
cd /d "%~dp0"
title AI Animation Agent - Setup

echo.
echo ==========================================
echo       AI ANIMATION AGENT - SETUP
echo ==========================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python 3.11 or newer and enable Add Python to PATH.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  python -m venv .venv
  if errorlevel 1 goto :failed
)

call ".venv\Scripts\activate.bat"
echo Installing project dependencies...
python -m pip install --upgrade pip
if errorlevel 1 goto :failed
python -m pip install -e ".[dev]"
if errorlevel 1 goto :failed

echo.
echo Setup completed. Double-click start.bat to run the API.
pause
exit /b 0

:failed
echo.
echo Setup failed. Copy the error above and share it for troubleshooting.
pause
exit /b 1
