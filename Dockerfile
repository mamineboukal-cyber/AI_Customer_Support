# The FastAPI backend. Build: docker compose build api
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.cache/huggingface

WORKDIR /app

# CPU torch first, otherwise sentence-transformers pulls the much larger CUDA build.
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY alembic.ini .
COPY migrations migrations
COPY app app
COPY data data

RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8000
# Bring the schema to head, load the catalog (the CSV file is its source of truth),
# ingest the seed knowledge base (data/knowledge_base: unchanged files are skipped, and a
# document uploaded in the dashboard is never overwritten), rebuild the chunks an upgrade
# left stale (usually none), then serve. The embedding model downloads on first use
# into HF_HOME (a volume in compose.yaml, so it is downloaded once).
CMD ["sh", "-c", "alembic upgrade head && python -m app.services.catalog && python -m app.ingestion.ingest_folder data/knowledge_base --keep && python -m app.ingestion.ingest refresh && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=*"]
