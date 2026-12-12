#!/usr/bin/env bash
# Start the whole MoroccoTech app for local development:
#   1. the Postgres + pgvector database (Docker, compose.yaml)
#   2. the database migrations (alembic upgrade head), the product catalog and the
#      seed knowledge base (data/knowledge_base)
#   3. the API on http://127.0.0.1:8000
#   4. the customer chat page on http://localhost:5173
#   5. the admin dashboard on http://localhost:5174
# Ctrl+C stops all of them.
#
# Linux/macOS: ./start.sh
# Windows: run it from Git Bash (or WSL): ./start.sh

set -euo pipefail

cd "$(dirname "$0")"

log() { printf '\n[start] %s\n' "$*"; }

if [ ! -f .env ]; then
  echo "[start] .env is missing: copy .env.example to .env and fill it in first." >&2
  exit 1
fi

# The admin dashboard needs a password and a secret key (app/auth.py).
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
"$PYTHON" -m app.catalog data/catalog/products.csv

log "Loading the seed knowledge base (data/knowledge_base; unchanged files are skipped)..."
"$PYTHON" -m app.ingestion.ingest_folder data/knowledge_base --keep

log "Rebuilding the chunks an upgrade left stale (usually none)..."
"$PYTHON" -m app.ingestion.ingest refresh

for app in frontend admin-frontend; do
  if [ ! -d "$app/node_modules" ]; then
    log "Installing $app packages (first run only)..."
    (cd "$app" && npm ci)
  fi
done

log "Starting the API on http://127.0.0.1:8000 ..."
"$PYTHON" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 &
PIDS+=($!)

log "Starting the chat page on http://localhost:5173 ..."
(cd frontend && npm run dev) &
PIDS+=($!)

log "Starting the admin dashboard on http://localhost:5174 ..."
(cd admin-frontend && npm run dev) &
PIDS+=($!)

log "All running. Press Ctrl+C to stop everything."

# If one of them stops (for example a port is already taken), stop the others too.
wait -n || true
