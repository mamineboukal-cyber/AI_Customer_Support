#!/usr/bin/env bash
# RAGAS before/after: the bot as it was before the eight review changes (commit
# bbc9a58) against the bot as it is now, on the same 50 questions.
#
#   ./evaluation/before_after.sh
#
# Needs: the database running (docker compose up -d db), .env with GEMINI_API_KEY,
# and pip install -r requirements-eval.txt. Calls Gemini about 200 times per version
# (answers, then grading); on the free tier this takes a while, and both steps resume
# where they stopped if you run the script again.
#
# The earlier version runs in its own git worktree (../moroccotech-before) and its own
# database (moroccotech_before), so your database and files are untouched.
# Result: evaluation/results/before_after.md
set -euo pipefail

BEFORE_COMMIT=bbc9a58
HERE="$(cd "$(dirname "$0")/.." && pwd)"
BEFORE_DIR="$HERE/../moroccotech-before"
BEFORE_DB=moroccotech_before

cd "$HERE"
PYTHON="${PYTHON:-}"
for dir in .venv venv; do
  if [ -z "$PYTHON" ] && [ -x "$dir/bin/python" ]; then PYTHON="$HERE/$dir/bin/python"; fi
  if [ -z "$PYTHON" ] && [ -x "$dir/Scripts/python.exe" ]; then PYTHON="$HERE/$dir/Scripts/python.exe"; fi
done
PYTHON="${PYTHON:-python3}"
set -a; . ./.env; set +a

log() { printf '\n[before/after] %s\n' "$*"; }

log "1/3 the earlier version ($BEFORE_COMMIT) in $BEFORE_DIR"
if [ ! -d "$BEFORE_DIR" ]; then git worktree add --detach "$BEFORE_DIR" "$BEFORE_COMMIT"; fi
cp .env "$BEFORE_DIR/.env"
# the same questions and references for both versions
cp evaluation/dataset.json "$BEFORE_DIR/evaluation/dataset.json"
docker compose exec -T db sh -c \
  "psql -U \"\$POSTGRES_USER\" -d postgres -tc \"SELECT 1 FROM pg_database WHERE datname = '$BEFORE_DB'\" | grep -q 1 \
   || createdb -U \"\$POSTGRES_USER\" $BEFORE_DB"
(
  cd "$BEFORE_DIR"
  export DATABASE_NAME=$BEFORE_DB
  "$PYTHON" -m alembic upgrade head
  "$PYTHON" -m app.ingestion.ingest_folder data/knowledge_base --keep
  "$PYTHON" -m evaluation.run_ragas
)

log "2/3 this version"
"$PYTHON" -m alembic upgrade head
"$PYTHON" -m app.catalog data/catalog/products.csv
"$PYTHON" -m app.ingestion.ingest_folder data/knowledge_base --keep
"$PYTHON" -m app.ingestion.ingest refresh
"$PYTHON" -m evaluation.run_ragas

log "3/3 the comparison"
"$PYTHON" -m evaluation.run_ragas compare --before "$BEFORE_DIR/evaluation/results/scores.jsonl"
