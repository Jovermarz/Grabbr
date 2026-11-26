#!/bin/bash
# Grabbr launcher for macOS / Linux
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is not installed. Get it from https://www.python.org/downloads/"; read -r; exit 1
fi
if [ ! -x ".venv/bin/python" ]; then
  echo "First-time setup, this takes a minute..."
  python3 -m venv .venv && .venv/bin/pip install --upgrade pip -q && .venv/bin/pip install -r requirements.txt -q
fi
exec .venv/bin/python app.py "$@"
