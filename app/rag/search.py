"""Hybrid search over the document chunks: vectors and keywords, merged by rank.

The vector search finds chunks with the same meaning in other words (or another
language); the keyword search finds chunks with the exact words of the query (a product
code, a city, "PayPal"), which vectors blur. Each returns its CANDIDATES best chunks;
Reciprocal Rank Fusion (RRF) merges the two lists: a chunk scores 1 / (RRF_K + rank)
in each list it is in, and the scores add up. RRF needs no tuning of how the two
scores compare (a cosine distance and a text rank are on different scales), and a
chunk found by both searches comes first.
"""
import re

from app.db import connect
from app.embeddings.embedding import MODEL_NAME, embed_query

CANDIDATES = 20
RRF_K = 60  # the usual constant: dampens the gap between the first ranks

_WORD = re.compile(r"\w+")


def keyword_query(text):
    """A Postgres tsquery that matches any word of the text ("x1 | price"), or None.
    Words are quoted, so no character of the text can act as a tsquery operator."""
    words = dict.fromkeys(w.lower() for w in _WORD.findall(text) if len(w) > 1)
    if not words:
        return None
    return " | ".join(f"'{w}'" for w in words)


def search(question, limit=3):
    """The `limit` best chunks for the question, as (text, score) pairs, best first.
    The score is the RRF score (higher is better). Only chunks embedded by the current
    model take part."""
    vec = embed_query(question)
    tsquery = keyword_query(question)
    with connect() as conn:
        by_vector = conn.execute(
            "SELECT id, content FROM document_chunks WHERE embedding_model = %s "
            "ORDER BY embedding <=> %s LIMIT %s",
            (MODEL_NAME, vec, CANDIDATES),
        ).fetchall()
        by_keyword = []
        if tsquery:
            by_keyword = conn.execute(
                "SELECT id, content FROM document_chunks, to_tsquery('simple', %s) q "
                "WHERE embedding_model = %s AND content_tsv @@ q "
                "ORDER BY ts_rank_cd(content_tsv, q) DESC, id LIMIT %s",
                (tsquery, MODEL_NAME, CANDIDATES),
            ).fetchall()
    return fuse([by_vector, by_keyword])[:limit]


def fuse(rankings):
    """Reciprocal Rank Fusion of lists of (id, text), best first in each list.
    Returns (text, score) pairs, best first; ties keep the order of the first list."""
    scores, texts = {}, {}
    for ranking in rankings:
        for rank, (chunk_id, text) in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)
            texts[chunk_id] = text
    ordered = sorted(scores, key=lambda chunk_id: -scores[chunk_id])
    return [(texts[chunk_id], scores[chunk_id]) for chunk_id in ordered]
