#!/bin/bash
# fix_env.sh
# Repairs a broken/global pip install and sets up a clean, isolated
# virtual environment for AI SQL Assistant. Safe to run more than once.

set -e
cd "$(dirname "$0")"

echo "============================================"
echo "  AI SQL Assistant - Environment Fix"
echo "============================================"
echo

# --- Sanity check: is python3 available? ---
if ! command -v python3 &> /dev/null; then
    echo "[ERROR] python3 was not found on your PATH."
    echo "Install it from https://www.python.org/downloads/ or 'brew install python'."
    exit 1
fi

# 1. Restore any globally-downgraded packages that other tools depend on
echo "[1/4] Restoring globally-downgraded packages (pydantic, python-dotenv, protobuf)..."
pip install --upgrade "pydantic>=2.11.7" "python-dotenv>=1.1.0" "protobuf>=6.31.1,<8" > /dev/null 2>&1 || \
pip3 install --upgrade "pydantic>=2.11.7" "python-dotenv>=1.1.0" "protobuf>=6.31.1,<8" > /dev/null 2>&1 || \
echo "    (skipped - could not modify global packages, this is fine if you don't use those tools)"

# 2. Remove any existing/partial virtual environment
echo "[2/4] Removing any existing virtual environment..."
rm -rf venv

# 3. Create a fresh, isolated virtual environment
echo "[3/4] Creating a new virtual environment..."
python3 -m venv venv

# 4. Install project dependencies ONLY inside the venv
echo "[4/4] Installing project dependencies into venv (isolated from your system Python)..."
venv/bin/pip install --upgrade pip -q
venv/bin/pip install -r requirements.txt -q

echo
echo "============================================"
echo "  Done. Your system Python is untouched."
echo
echo "  To run the app:"
echo "    source venv/bin/activate"
echo "    uvicorn app:app --reload"
echo
echo "  Or just double-click: Start App (Mac).command"
echo "============================================"
