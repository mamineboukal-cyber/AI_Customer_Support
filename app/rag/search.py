from app.db import connect
from app.embeddings.embedding import MODEL_NAME, embed_query


def search(question, limit=3):
    """The `limit` chunks closest to the question, as (text, cosine distance) pairs.
    Only chunks embedded by the current model are compared."""
    vec = embed_query(question)
    with connect() as conn:
        rows = conn.execute(
            "SELECT content, embedding <=> %s AS distance FROM document_chunks "
            "WHERE embedding_model = %s ORDER BY distance LIMIT %s",
            (vec, MODEL_NAME, limit),
        ).fetchall()
    return [(content, distance) for content, distance in rows]
