"""The embedding model: text -> a 384-number vector, the same for the documents and for
the questions, so that similar meanings are close.

The default model, sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2, was
trained on about 50 languages: a question in Arabic, French or Darija finds an English
passage without translation. It won the comparison on the previous knowledge base
(evaluation/embedding_benchmark.py): right chunk first for 70% of the questions across
the five languages, against 50% for intfloat/multilingual-e5-small and 35% for the old
English-only BAAI/bge-small-en-v1.5, and it is the only one that finds Darija written in
Latin letters. It reads at most 128 tokens of a text, so chunks are kept short
(app/ingestion/chunk_documents.py).
EMBEDDING_MODEL in .env picks another model; it must give 384 numbers (the column is
vector(384)). E5 models expect a "query: " or "passage: " prefix: it is added here for
them, never by the callers. Every chunk records the model that made its vector (embedding_model), and
search only compares vectors of the current model. After changing the model, run

    python -m app.embeddings.embedding

which re-embeds every chunk made by another model (and any chunk without a vector).
"""
import logging
import os
import sys
from functools import lru_cache

import psycopg
from dotenv import load_dotenv
from pgvector.psycopg import register_vector

load_dotenv()

log = logging.getLogger(__name__)

MODEL_NAME = os.getenv(
    "EMBEDDING_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
)
BATCH_SIZE = 64


def _prefixes(model_name):
    """(query prefix, passage prefix) the model was trained with."""
    if "e5" in model_name.lower().split("/")[-1]:
        return "query: ", "passage: "
    return "", ""


QUERY_PREFIX, PASSAGE_PREFIX = _prefixes(MODEL_NAME)


@lru_cache(maxsize=1)
def get_model():
    """Loaded on first use, not at import: importing the app (tests, the admin command
    line, a health check) does not wait for the model to load."""
    from sentence_transformers import SentenceTransformer

    log.info("loading the embedding model %s", MODEL_NAME)
    return SentenceTransformer(MODEL_NAME)


def embed_query(text):
    """The vector of a customer's question (or a search query)."""
    return get_model().encode(QUERY_PREFIX + text, normalize_embeddings=True)


def embed_passages(texts):
    """The vectors of stored texts (document chunks, saved answers), in order."""
    return get_model().encode(
        [PASSAGE_PREFIX + t for t in texts], normalize_embeddings=True, batch_size=BATCH_SIZE
    )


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


def embed_chunks(conn=None):
    """Give every chunk a vector of the current model. Returns how many were embedded.
    Loads the model only when there is something to do."""
    own = conn is None
    conn = conn or get_conn()
    try:
        rows = conn.execute(
            "SELECT id, content FROM document_chunks "
            "WHERE embedding IS NULL OR embedding_model IS DISTINCT FROM %s ORDER BY id",
            (MODEL_NAME,),
        ).fetchall()
        for start in range(0, len(rows), BATCH_SIZE):
            batch = rows[start:start + BATCH_SIZE]
            vectors = embed_passages([content for _, content in batch])
            with conn.cursor() as cur:
                cur.executemany(
                    "UPDATE document_chunks SET embedding = %s, embedding_model = %s "
                    "WHERE id = %s",
                    [(vec, MODEL_NAME, chunk_id)
                     for (chunk_id, _), vec in zip(batch, vectors, strict=True)],
                )
        conn.commit()
    finally:
        if own:
            conn.close()
    return len(rows)


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    count = embed_chunks()
    log.info("embedded %s chunks with %s", count, MODEL_NAME)
    return 0


if __name__ == "__main__":
    sys.exit(main())
