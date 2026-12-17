#!/usr/bin/env bash
# Start the whole PolyChat AI app for local development:
#   1. the Postgres + pgvector database (Docker, compose.yaml)
#   2. the database migrations (alembic upgrade head), the product catalog and the
#      seed knowledge base (data/knowledge_base)
#   3. the API on http://127.0.0.1:$API_PORT (8000 unless API_PORT says otherwise)
#   4. the customer chat page on http://localhost:5173
#   5. the admin dashboard on http://localhost:5174
# Ctrl+C stops all of them.
#
# Linux/macOS: ./start.sh
# Windows: run it from Git Bash (or WSL): ./start.sh
#
# API_PORT comes from the environment, else from .env, else 8000. It is exported, so
# both Vite dev servers forward their API calls to the same port.
# ./start.sh --print-api-port prints the port it would use and starts nothing.

set -euo pipefail

cd "$(dirname "$0")"

log() { printf '\n[start] %s\n' "$*"; }

# The value of KEY in .env (the last line that sets it, "export KEY=" too), without
# quotes, spaces or a trailing "# comment"; empty if none.
env_file_value() {
  [ -f .env ] || return 0
  { grep -E "^(export[[:space:]]+)?$1=" .env || true; } | tail -n 1 | cut -d= -f2- \
    | cut -d'#' -f1 | tr -d "\"' \r"
}

# Like every command of the project, a variable set in the environment wins over .env.
API_PORT="${API_PORT:-$(env_file_value API_PORT)}"
API_PORT="${API_PORT:-8000}"
if ! [[ "$API_PORT" =~ ^[0-9]+$ ]] || [ "$API_PORT" -lt 1 ] || [ "$API_PORT" -gt 65535 ]; then
  echo "[start] API_PORT must be a port number (1-65535), got: $API_PORT" >&2
  exit 1
fi
export API_PORT

if [ "${1:-}" = "--print-api-port" ]; then
  echo "$API_PORT"
  exit 0
fi

if [ ! -f .env ]; then
  echo "[start] .env is missing: copy .env.example to .env and fill it in first." >&2
  exit 1
fi

# The admin dashboard needs a password and a secret key (app/core/auth.py).
if ! grep -Eq '^ADMIN_PASSWORD=.+' .env || ! grep -Eq '^ADMIN_SECRET_KEY=.{32,}' .env; then
  echo "[start] Note: set ADMIN_PASSWORD and ADMIN_SECRET_KEY in .env to sign in to the admin dashboard." >&2
  echo "[start]       Make a secret key with: python -c \"import secrets; print(secrets.token_urlsafe(48))\"" >&2
fi

# Python: use the project's virtual environment when there is one.
PYTHON=""
for dir in .venv venv; do
  if [ -x "$dir/bin/python" ]; then PYTHON="$dir/bin/python"; break; fi
  if [ -x "$dir/Scripts/python.exe" ]; then PYTHON="$dir/Scripts/python.exe"; break; fi
done
if [ -z "$PYTHON" ]; then
  if command -v python3 >/dev/null 2>&1; then PYTHON=python3; else PYTHON=python; fi
fi

PIDS=()

stop_pid() {
  local pid=$1
  # On Windows (Git Bash) kill the whole Windows process tree, so node/vite and
  # uvicorn do not keep running after the script ends.
  if [ -r "/proc/$pid/winpid" ] && command -v taskkill >/dev/null 2>&1; then
    taskkill //F //T //PID "$(cat "/proc/$pid/winpid")" >/dev/null 2>&1 || true
  fi
  kill "$pid" 2>/dev/null || true
}

cleanup() {
  trap - INT TERM EXIT
  log "Stopping..."
  for pid in "${PIDS[@]}"; do stop_pid "$pid"; done
  wait 2>/dev/null || true
  docker compose stop db >/dev/null 2>&1 || true
  log "Everything is stopped."
}
trap cleanup INT TERM EXIT

log "Starting the database (Docker)..."
docker compose up -d --wait db

log "Applying database migrations..."
"$PYTHON" -m alembic upgrade head

log "Loading the product catalog (data/catalog/products.csv)..."
"$PYTHON" -m app.services.catalog data/catalog/products.csv

log "Loading the seed knowledge base (data/knowledge_base; unchanged files are skipped)..."
"$PYTHON" -m app.ingestion.ingest_folder data/knowledge_base --keep

log "Rebuilding the chunks an upgrade left stale (usually none)..."
"$PYTHON" -m app.ingestion.ingest refresh

for app in frontend/chat frontend/dashboard; do
  if [ ! -d "$app/node_modules" ]; then
    log "Installing $app packages (first run only)..."
    (cd "$app" && npm ci)
  fi
done

log "Starting the API on http://127.0.0.1:$API_PORT ..."
"$PYTHON" -m uvicorn app.main:app --host 127.0.0.1 --port "$API_PORT" &
PIDS+=($!)

log "Starting the chat page on http://localhost:5173 ..."
(cd frontend/chat && npm run dev) &
PIDS+=($!)

log "Starting the admin dashboard on http://localhost:5174 ..."
(cd frontend/dashboard && npm run dev) &
PIDS+=($!)

log "All running. Press Ctrl+C to stop everything."

# If one of them stops (for example a port is already taken), stop the others too.
wait -n || true
