"""What each bot reply was built from: its sources, stored next to the reply
(message_sources, migration 0017) and shown under it on the admin conversation page.

A source is one thing the bot was given before it wrote the reply: a document chunk or
an admin's saved answer found by search_documents, or a product found by
lookup_products. Its name and text are copied when the reply is stored, so the
dashboard keeps showing what the reply was really built from after the knowledge base
is replaced.

Each source is a dict:
    kind        "document", "saved_answer" or "product"
    name        the document's title, the saved answer's question, or the product's name
    content     the text the bot read (cut at CONTENT_MAX_CHARS)
    query       the query the model wrote for that search or lookup
    score       the hybrid search's RRF score (None for a product)
    similarity  the cosine similarity of the chunk to the query (None for a product)
    chunk_id    the chunk's id at the time (None for a product)
"""
import logging

log = logging.getLogger(__name__)

KINDS = ("document", "saved_answer", "product")
CONTENT_MAX_CHARS = 2000
MAX_SOURCES = 20  # a reply is never built from more: one model run makes few searches


def document_sources(query, documents):
    """Sources of one search: `documents` are the retriever documents of
    app.core.tracing.chunk_documents (page_content, metadata)."""
    sources = []
    for doc in documents:
        meta = doc.get("metadata") or {}
        sources.append({
            "kind": meta.get("kind") if meta.get("kind") in KINDS else "document",
            "name": meta.get("source") or "",
            "content": doc.get("page_content") or "",
            "query": query,
            "score": meta.get("score"),
            "similarity": meta.get("similarity"),
            "chunk_id": meta.get("chunk_id"),
        })
    return sources


def product_sources(query, products):
    """Sources of one catalog lookup: the products found (app.services.catalog.Product)."""
    return [
        {"kind": "product", "name": f"{p.name} ({p.sku})", "content": p.text(),
         "query": query, "score": None, "similarity": None, "chunk_id": None}
        for p in products
    ]


def plain_sources(texts):
    """Sources for texts with nothing known about them (a tool that returns only text)."""
    return [{"kind": "document", "name": "", "content": t, "query": None, "score": None,
             "similarity": None, "chunk_id": None} for t in texts]


def _key(source):
    if source.get("chunk_id") is not None:
        return ("chunk", source["chunk_id"])
    return (source["kind"], source.get("name"), source.get("content"))


def merge(sources):
    """The sources in the order they were found, each once (the same chunk or product
    found by two queries keeps its first place and its best score), at most
    MAX_SOURCES."""
    merged = {}
    for source in sources:
        key = _key(source)
        if key not in merged:
            merged[key] = dict(source)
            continue
        kept = merged[key]
        for field in ("score", "similarity"):
            if source.get(field) is not None and (
                kept.get(field) is None or source[field] > kept[field]
            ):
                kept[field] = source[field]
    return list(merged.values())[:MAX_SOURCES]


def save_sources(conn, message_id, sources):
    """Store the reply's sources in the caller's transaction, in order. Returns how
    many were stored."""
    rows = [
        (message_id, position, s["kind"], s.get("name") or "",
         (s.get("content") or "")[:CONTENT_MAX_CHARS], s.get("query"),
         s.get("score"), s.get("similarity"), s.get("chunk_id"))
        for position, s in enumerate(merge(sources))
        if s.get("kind") in KINDS
    ]
    if rows:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO message_sources (message_id, position, kind, name, content, "
                "query, score, similarity, chunk_id) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                rows,
            )
    return len(rows)


def save_sources_safely(conn, message_id, sources):
    """save_sources() in a savepoint: a failure is logged and stores nothing, and the
    reply itself is still saved (the sources only explain it)."""
    if not sources or message_id is None:
        return 0
    try:
        with conn.transaction():
            return save_sources(conn, message_id, sources)
    except Exception as e:
        log.exception("could not store the sources of message %s: %s", message_id, e)
        return 0


def sources_by_message(conn, message_ids):
    """{message_id: [source, ...]} for these messages, each list in order."""
    if not message_ids:
        return {}
    rows = conn.execute(
        "SELECT message_id, kind, name, content, query, score, similarity "
        "FROM message_sources WHERE message_id = ANY(%s) ORDER BY message_id, position",
        (list(message_ids),),
    ).fetchall()
    found = {}
    for message_id, kind, name, content, query, score, similarity in rows:
        found.setdefault(message_id, []).append({
            "kind": kind, "name": name, "content": content, "query": query,
            "score": score, "similarity": similarity,
        })
    return found
