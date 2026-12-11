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
    return [(hit["text"], hit["score"]) for hit in search_chunks(question, limit)]


# Where a chunk comes from: its document's title (or file name), or the question of the
# admin's saved answer it holds (migration 0010); and the cosine similarity of its
# vector to the query, computed for every candidate (keyword hits included).
_SOURCE = """
    CASE WHEN c.document_id IS NOT NULL THEN 'document' ELSE 'saved_answer' END,
    coalesce(nullif(d.title, ''), d.source_name, q.question, ''),
    1 - (c.embedding <=> %(vec)s)
"""
_FROM = """
    FROM document_chunks c
    LEFT JOIN documents d ON d.id = c.document_id
    LEFT JOIN unanswered_questions q ON q.id = c.unanswered_question_id
"""


def search_chunks(question, limit=3):
    """search() with where each chunk comes from: dicts {id, text, score, similarity,
    kind ("document" or "saved_answer"), name}, best first. `score` is the RRF score
    that orders them; `similarity` the cosine similarity of the chunk to the question
    (-1 to 1), easier to read on the dashboard (app/rag/sources.py)."""
    vec = embed_query(question)
    tsquery = keyword_query(question)
    params = {"vec": vec, "model": MODEL_NAME, "n": CANDIDATES, "tsquery": tsquery}
    with connect() as conn:
        by_vector = conn.execute(
            f"SELECT c.id, c.content, {_SOURCE} {_FROM} WHERE c.embedding_model = %(model)s "
            "ORDER BY c.embedding <=> %(vec)s LIMIT %(n)s",
            params,
        ).fetchall()
        by_keyword = []
        if tsquery:
            by_keyword = conn.execute(
                f"SELECT c.id, c.content, {_SOURCE} {_FROM}, to_tsquery('simple', %(tsquery)s) tq "
                "WHERE c.embedding_model = %(model)s AND c.content_tsv @@ tq "
                "ORDER BY ts_rank_cd(c.content_tsv, tq) DESC, c.id LIMIT %(n)s",
                params,
            ).fetchall()
    about = {row[0]: row[2:] for row in by_vector + by_keyword}
    ranked = fuse([[row[:2] for row in by_vector], [row[:2] for row in by_keyword]],
                  with_ids=True)
    hits = []
    for chunk_id, text, score in ranked[:limit]:
        kind, name, similarity = about[chunk_id]
        hits.append({"id": chunk_id, "text": text, "score": score,
                     "similarity": None if similarity is None else float(similarity),
                     "kind": kind, "name": name})
    return hits


def fuse(rankings, with_ids=False):
    """Reciprocal Rank Fusion of lists of (id, text), best first in each list.
    Returns (text, score) pairs, best first; ties keep the order of the first list.
    with_ids=True: (id, text, score) triples."""
    scores, texts = {}, {}
    for ranking in rankings:
        for rank, (chunk_id, text) in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)
            texts[chunk_id] = text
    ordered = sorted(scores, key=lambda chunk_id: -scores[chunk_id])
    if with_ids:
        return [(chunk_id, texts[chunk_id], scores[chunk_id]) for chunk_id in ordered]
    return [(texts[chunk_id], scores[chunk_id]) for chunk_id in ordered]
