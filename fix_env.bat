@echo off
setlocal enabledelayedexpansion
title AI SQL Assistant - Environment Fix
cd /d "%~dp0"

echo ============================================
echo   AI SQL Assistant - Environment Fix
echo ============================================
echo.

REM --- Sanity check: is python available? ---
where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python was not found on your PATH.
    echo Please install Python 3.11+ from https://www.python.org/downloads/
    echo and make sure "Add Python to PATH" is checked during installation.
    pause
    exit /b 1
)

echo [1/4] Restoring globally-downgraded packages (pydantic, python-dotenv, protobuf)...
pip install --upgrade "pydantic>=2.11.7" "python-dotenv>=1.1.0" "protobuf>=6.31.1,<8" >nul 2>nul

echo [2/4] Removing any existing virtual environment...
if exist venv rmdir /s /q venv

echo [3/4] Creating a new virtual environment...
python -m venv venv

echo [4/4] Installing project dependencies into venv (isolated from your system Python)...
venv\Scripts\pip install --upgrade pip -q
venv\Scripts\pip install -r requirements.txt -q

echo.
echo ============================================
echo   Done. Your system Python is untouched.
echo.
echo   To run the app:
echo     venv\Scripts\activate
echo     uvicorn app:app --reload
echo.
echo   Or just double-click: Start App.bat
echo ============================================
pause
