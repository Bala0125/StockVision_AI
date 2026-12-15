#!/usr/bin/env bash
# ==========================================================
#  StockVision AI - macOS / Linux launcher
#  Run with:  ./run.sh     (or: bash run.sh)
# ==========================================================
set -e
cd "$(dirname "$0")"

# ---- 1. Find Python 3.10+
PY=""
for cand in python3 python; do
    if command -v "$cand" >/dev/null 2>&1 && \
       "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
        PY="$cand"; break
    fi
done
if [ -z "$PY" ]; then
    echo ""
    echo "  Python 3.10 or newer was not found."
    echo "  macOS:  install from https://www.python.org/downloads/ (or: brew install python)"
    echo "  Linux:  sudo apt install python3 python3-venv   (Debian/Ubuntu)"
    echo "  Then run ./run.sh again."
    echo ""
    exit 1
fi

# ---- 2. Create the virtual environment on first run
if [ ! -x "venv/bin/python" ]; then
    echo "Creating virtual environment (first run only)..."
    if ! "$PY" -m venv venv; then
        echo "Could not create the virtual environment. On Debian/Ubuntu: sudo apt install python3-venv"
        exit 1
    fi
fi

# ---- 3. Install / update requirements when requirements.txt changed
if ! cmp -s requirements.txt venv/.requirements_installed; then
    echo "Installing required packages - this takes a few minutes the first time..."
    venv/bin/python -m pip install --upgrade pip --quiet
    venv/bin/python -m pip install -r requirements.txt
    cp requirements.txt venv/.requirements_installed
fi

# ---- 4. Start the app (opens your browser automatically)
exec venv/bin/python launch.py
