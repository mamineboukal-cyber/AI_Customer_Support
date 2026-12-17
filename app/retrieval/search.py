"""Hybrid search over the document chunks: vectors and keywords, merged by rank.

The vector search finds chunks with the same meaning in other words (or another
language); the keyword search finds chunks with the exact words of the query (a product
code, a city, "PayPal"), which vectors blur. Each returns its CANDIDATES best chunks;
Reciprocal Rank Fusion (RRF) merges the two lists: a chunk scores 1 / (RRF_K + rank)
in each list it is in, and the scores add up. RRF needs no tuning of how the two
scores compare (a cosine distance and a text rank are on different scales), and a
chunk found by both searches comes first.

The keyword search uses the 'simple' text config (no stemming, no stop words), because
customers write in several languages. So "the", "is" or "le" would count as much as
"warranty", and a long chunk that repeats them would come first. Instead of a stop-word
list per language, the keyword search skips the words found in more than half of the
chunks (COMMON_SHARE), as scikit-learn's max_df=0.5 does: in this knowledge base that
is "the" and "and", whatever the language. A small knowledge base (fewer than
MIN_CHUNKS_FOR_COMMON chunks) keeps every word.
"""
import re

from app.core.db import connect
from app.retrieval.embeddings import MODEL_NAME, embed_query

CANDIDATES = 20
RRF_K = 60  # the usual constant: dampens the gap between the first ranks
COMMON_SHARE = 0.5
MIN_CHUNKS_FOR_COMMON = 20

_WORD = re.compile(r"\w+")


def query_words(text):
    """The words of the text the keyword search can use: lowercased, once each, in order."""
    return list(dict.fromkeys(w.lower() for w in _WORD.findall(text) if len(w) > 1))


def keyword_query(text, skip=()):
    """A Postgres tsquery that matches any word of the text ("x1 | price"), or None.
    Words in `skip` are left out, unless that would leave none. Words are quoted, so no
    character of the text can act as a tsquery operator."""
    words = query_words(text)
    kept = [w for w in words if w not in skip] or words
    if not kept:
        return None
    return " | ".join(f"'{w}'" for w in kept)


def common_words(conn, words, model=MODEL_NAME):
    """The words found in more than COMMON_SHARE of the chunks of this embedding model
    (the GIN index on content_tsv counts them). Empty for a small knowledge base."""
    if not words:
        return set()
    total = conn.execute(
        "SELECT count(*) FROM document_chunks WHERE embedding_model = %s", (model,)
    ).fetchone()[0]
    if total < MIN_CHUNKS_FOR_COMMON:
        return set()
    rows = conn.execute(
        "SELECT w, (SELECT count(*) FROM document_chunks c WHERE c.embedding_model = %s "
        "AND c.content_tsv @@ to_tsquery('simple', quote_literal(w))) "
        "FROM unnest(%s::text[]) w",
        (model, words),
    ).fetchall()
    return {word for word, found in rows if found > COMMON_SHARE * total}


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
    (-1 to 1), easier to read on the dashboard (app/retrieval/sources.py)."""
    vec = embed_query(question)
    params = {"vec": vec, "model": MODEL_NAME, "n": CANDIDATES}
    with connect() as conn:
        tsquery = keyword_query(question, skip=common_words(conn, query_words(question)))
        params["tsquery"] = tsquery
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
