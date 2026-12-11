import logging
import os
from functools import lru_cache

import psycopg
from dotenv import load_dotenv
from pgvector.psycopg import register_vector

load_dotenv()

log = logging.getLogger(__name__)

MODEL_NAME = "BAAI/bge-small-en-v1.5"


@lru_cache(maxsize=1)
def get_model():
    """Loaded on first use, not at import: importing the app (tests, the admin command
    line, a health check) no longer waits for the model to load."""
    from sentence_transformers import SentenceTransformer

    log.info("loading the embedding model %s", MODEL_NAME)
    return SentenceTransformer(MODEL_NAME)


def embedder(text):
    return get_model().encode(text, normalize_embeddings=True)


def get_conn():
    conn = psycopg.connect(
        dbname=os.getenv("DATABASE_NAME"),
        user=os.getenv("DATABASE_USER"),
        password=os.getenv("DATABASE_PASSWORD"),
        host=os.getenv("DATABASE_HOST"),
        port=int(os.getenv("DATABASE_PORT")),
    )
    register_vector(conn)
    return conn


def embed_chunks():
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, content FROM document_chunks WHERE embedding IS NULL"
    ).fetchall()

    for chunk_id, content in rows:
        vec = embedder(content)
        conn.execute(
            "UPDATE document_chunks SET embedding = %s WHERE id = %s",
            (vec, chunk_id),
        )

    conn.commit()
    conn.close()
    print(f"Embedded {len(rows)} chunks")


if __name__ == "__main__":
    embed_chunks()