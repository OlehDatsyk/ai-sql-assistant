#!/bin/bash
set -e
cd "$(dirname "$0")"

echo "==============================================================="
echo "  AI SQL Assistant - macOS Launcher (Was made by Oleh Datsyk)"
echo "==============================================================="
echo

# --- Check Python is installed ---
if ! command -v python3 &> /dev/null; then
    echo "[ERROR] python3 was not found."
    echo "Install it with: brew install python"
    echo "or download it from https://www.python.org/downloads/"
    read -p "Press Enter to exit..."
    exit 1
fi

# --- Create virtual environment if missing ---
if [ ! -d "venv" ]; then
    echo "[1/4] Creating virtual environment..."
    python3 -m venv venv
else
    echo "[1/4] Virtual environment already exists, skipping creation."
fi

# --- Activate virtual environment ---
echo "[2/4] Activating virtual environment..."
source venv/bin/activate

# --- Install dependencies ---
echo "[3/4] Installing dependencies (this may take a minute the first time)..."
pip install --upgrade pip > /dev/null
pip install -r requirements.txt

# --- Check for .env file ---
if [ ! -f ".env" ]; then
    echo
    echo "[WARNING] No .env file found. Copying .env.example to .env"
    cp .env.example .env
    echo "Please edit .env and add your OPENAI_API_KEY (optional but recommended)."
    echo
fi

# --- Launch the app ---
echo "[4/4] Starting AI SQL Assistant on http://localhost:3004 ..."
echo "Press CTRL+C to stop the server."
echo
uvicorn app:app --reload --host 0.0.0.0 --port 3004
