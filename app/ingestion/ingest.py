"""Ingest ONE file: add or update its document, rebuild only its chunks, in one transaction."""
import hashlib
import re
from pathlib import Path
from typing import Literal

import psycopg

from app.embeddings.embedding import MODEL_NAME, embed_chunks, embed_passages, get_conn
from app.ingestion.chunk_documents import split_text
from app.ingestion.loaders import load_text

TITLE_MAX = 50  # documents.title is varchar(50)

# Words of a file name that decide its category (whole words, so "returning_customers"
# is not "returns"). The first word of the name that is listed wins ("store-pickup" is
# "stores"); a name with no listed word is "general".
CATEGORY_WORDS = {
    "faq": "faq", "faqs": "faq",
    "shipping": "shipping", "delivery": "shipping", "deliveries": "shipping",
    "payment": "payment", "payments": "payment",
    "installment": "payment", "installments": "payment",
    "product": "products", "products": "products",
    "return": "returns", "returns": "returns", "refund": "returns", "refunds": "returns",
    "damaged": "returns",
    "warranty": "warranty", "warranties": "warranty",
    "order": "orders", "orders": "orders",
    "store": "stores", "stores": "stores",
    "promotion": "promotions", "promotions": "promotions", "gift": "promotions",
    "account": "account", "privacy": "account",
    "support": "support",
    "business": "business",
}


def category_for(stem: str) -> str:
    for word in re.split(r"[^a-z0-9]+", stem.lower()):
        if word in CATEGORY_WORDS:
            return CATEGORY_WORDS[word]
    return "general"


def connect() -> psycopg.Connection:
    """Connection for ingestion. Autocommit on purpose: with it off, any earlier statement
    opens an implicit transaction and conn.transaction() becomes a savepoint that never
    commits; with it on, each `with conn.transaction()` is one real transaction."""
    conn = get_conn()
    conn.autocommit = True
    return conn


def ingest_file(
    path: Path,
    conn: psycopg.Connection,
    category: str | None = None,
    origin: Literal["seed", "upload"] = "upload",
) -> Literal["created", "updated", "skipped", "protected"]:
    """category=None derives it from the file name (category_for).

    origin="seed" is the start-up ingestion of data/knowledge_base. It must never
    overwrite a document an admin uploaded: such a document is left alone and the
    status is "protected" (see documents.origin, migration 0020). A document whose
    stored text equals the seed file's is the seed's own, whoever stored it.
    Every other caller (the dashboard upload, the inbox) is an "upload": it replaces
    any document of the same name and takes it over."""
    if not conn.autocommit:
        raise ValueError("ingest_file needs an autocommit connection (use connect())")
    # Read and validate before touching the database: an unsupported or empty
    # file never reaches it.
    text = load_text(path)
    # Identity = lowercased name without extension: Shipping.md, shipping.txt and later
    # shipping.pdf are one document (lowercase CHECK in 0003, stems since 0004).
    source_name = path.stem.lower()
    title = path.stem[:TITLE_MAX]
    category = category or category_for(path.stem)
    content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()

    with conn.transaction():
        existing = conn.execute(
            "SELECT id, content_hash, title, category, origin FROM documents "
            "WHERE source_name = %s FOR UPDATE",
            (source_name,),
        ).fetchone()
        if existing and origin == "seed" and existing[4] != "seed":
            if existing[1] != content_hash:
                return "protected"
            conn.execute("UPDATE documents SET origin = 'seed' WHERE id = %s", (existing[0],))
        if existing and existing[1] == content_hash:
            if (existing[2], existing[3]) == (title, category):
                return "skipped"
            # Same text, new title/category: the chunks and embeddings are still right.
            conn.execute(
                "UPDATE documents SET title = %s, category = %s WHERE id = %s",
                (title, category, existing[0]),
            )
            return "updated"

        document_id = conn.execute(
            "INSERT INTO documents (title, category, content, source_name, content_hash, origin) "
            "VALUES (%s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (source_name) DO UPDATE SET "
            "title = EXCLUDED.title, category = EXCLUDED.category, "
            "content = EXCLUDED.content, content_hash = EXCLUDED.content_hash, "
            "origin = EXCLUDED.origin "
            "RETURNING id",
            (title, category, text, source_name, content_hash, origin),
        ).fetchone()[0]

        _rebuild_chunks(conn, document_id, text)

    return "updated" if existing else "created"


def _rebuild_chunks(conn, document_id, text):
    """Replace the document's chunks (inside the caller's transaction)."""
    conn.execute("DELETE FROM document_chunks WHERE document_id = %s", (document_id,))
    pieces = split_text(text)
    vectors = embed_passages(pieces)
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO document_chunks "
            "(document_id, content, chunk_index, embedding, embedding_model) "
            "VALUES (%s, %s, %s, %s, %s)",
            [(document_id, piece, i, vectors[i], MODEL_NAME) for i, piece in enumerate(pieces)],
        )


def rechunk_all(conn: psycopg.Connection, stale_only: bool = False) -> int:
    """Split stored documents again with the current chunking and embed them: run after
    a change to app/ingestion/chunk_documents.py. The documents' text is already in the
    database, so the files are not needed. One transaction per document.
    stale_only: only the documents with a chunk of another embedding model (or none).
    Returns how many documents were rebuilt."""
    if not conn.autocommit:
        raise ValueError("rechunk_all needs an autocommit connection (use connect())")
    where = (
        "WHERE EXISTS (SELECT 1 FROM document_chunks c WHERE c.document_id = d.id "
        "AND (c.embedding IS NULL OR c.embedding_model IS DISTINCT FROM %s))"
        if stale_only else ""
    )
    params = (MODEL_NAME,) if stale_only else ()
    ids = [row[0] for row in conn.execute(
        f"SELECT id FROM documents d {where} ORDER BY id", params
    ).fetchall()]
    for document_id in ids:
        with conn.transaction():
            text = conn.execute(
                "SELECT content FROM documents WHERE id = %s FOR UPDATE", (document_id,)
            ).fetchone()[0]
            _rebuild_chunks(conn, document_id, text)
    return len(ids)


def refresh(conn: psycopg.Connection) -> tuple[int, int]:
    """After an upgrade: the documents whose chunks were made by another embedding
    model are split and embedded again (the chunking changed along with the model), then
    any other chunk without a current vector (a saved answer) is embedded. Does nothing,
    and loads no model, when everything is current. Returns (documents, other chunks)."""
    documents = rechunk_all(conn, stale_only=True)
    return documents, embed_chunks(conn)


if __name__ == "__main__":
    # python -m app.ingestion.ingest rechunk   every document, after a chunking change
    # python -m app.ingestion.ingest refresh   only what an upgrade left stale (start.sh)
    import sys

    command = sys.argv[1:]
    if command not in (["rechunk"], ["refresh"]):
        sys.exit("usage: python -m app.ingestion.ingest rechunk|refresh")
    with connect() as _conn:
        if command == ["rechunk"]:
            print(f"rechunked {rechunk_all(_conn)} documents")
        else:
            docs, others = refresh(_conn)
            print(f"refreshed {docs} documents and {others} other chunks")
