@echo off
setlocal enabledelayedexpansion
title AI SQL Assistant - Startup

echo =================================================================
echo   AI SQL Assistant - Windows Launcher (Was made by Oleh Datsyk)
echo =================================================================
echo.

REM --- Check Python is installed ---
where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python was not found on your PATH.
    echo Please install Python 3.11+ from https://www.python.org/downloads/
    echo and make sure "Add Python to PATH" is checked during installation.
    pause
    exit /b 1
)

REM --- Create virtual environment if missing ---
if not exist "venv\" (
    echo [1/4] Creating virtual environment...
    python -m venv venv
) else (
    echo [1/4] Virtual environment already exists, skipping creation.
)

REM --- Activate virtual environment ---
echo [2/4] Activating virtual environment...
call venv\Scripts\activate.bat

REM --- Install dependencies ---
echo [3/4] Installing dependencies (this may take a minute the first time)...
python -m pip install --upgrade pip >nul
pip install -r requirements.txt

REM --- Check for .env file ---
if not exist ".env" (
    echo.
    echo [WARNING] No .env file found. Copying .env.example to .env
    copy .env.example .env >nul
    echo Please edit .env and add your OPENAI_API_KEY ^(optional but recommended^).
    echo.
)

REM --- Launch the app ---
echo [4/4] Starting AI SQL Assistant on http://localhost:3004 ...
echo Press CTRL+C to stop the server.
echo.
uvicorn app:app --reload --host 0.0.0.0 --port 3004

pause
