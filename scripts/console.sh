#!/usr/bin/env bash
# Start the talk-to-the-caller console and open it in the browser.
#   ./scripts/console.sh            (port 8765)
#   PORT=9000 ./scripts/console.sh
set -euo pipefail
cd "$(dirname "$0")/.."
PORT="${PORT:-8765}"

if [ ! -x .venv/bin/uvicorn ]; then
  echo "No .venv yet. Run: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
  exit 1
fi

# Ollama is the free local brain when no cloud key is set; start it if it's installed and not running.
if command -v ollama >/dev/null 2>&1 && ! curl -s -m 2 http://localhost:11434/api/tags >/dev/null; then
  echo "Starting Ollama…"
  (ollama serve >/dev/null 2>&1 &)
  sleep 2
fi

if curl -s -m 2 "http://localhost:$PORT/api/health" >/dev/null; then
  echo "Console already running."
else
  echo "Starting the console on http://localhost:$PORT (Ctrl+C to stop)…"
  (sleep 2 && open "http://localhost:$PORT" 2>/dev/null || true) &
  exec .venv/bin/uvicorn app.web:app --port "$PORT"
fi
open "http://localhost:$PORT" 2>/dev/null || echo "Open http://localhost:$PORT"
