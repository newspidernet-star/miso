#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
fi

HOST="${MISO_HOST:-127.0.0.1}"
PORT="${MISO_PORT:-8788}"
PY="python3"
if [ -x ".venv/bin/python" ]; then
  PY=".venv/bin/python"
fi

echo "Starting Miso on http://${HOST}:${PORT} using ${PY} ..."
exec "${PY}" server.py --host "${HOST}" --port "${PORT}"
