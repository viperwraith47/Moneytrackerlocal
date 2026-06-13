#!/bin/zsh

cd "$(dirname "$0")"

echo "Starting Money Tracker..."
echo "This window keeps the app running. Close it or press Control+C to stop."

sleep 1
open "http://127.0.0.1:8000/"

PYTHONPYCACHEPREFIX="$PWD/.pycache" python3 app.py
