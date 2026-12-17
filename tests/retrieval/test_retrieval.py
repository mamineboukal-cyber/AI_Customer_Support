"""Retrieval checks with no Gemini call. Needs the real DB migrated (alembic upgrade head)
and seeded (python -m app.ingestion.ingest_folder data/knowledge_base --keep).
Product facts (prices, stock, colors, warranties) are in the catalog: tests/services/test_catalog.py."""
import pytest

from app.retrieval.embeddings import get_conn
from app.retrieval.search import search

CASES = [
    ("Can I pay with cash on delivery?", "Cash on delivery is available everywhere in Morocco"),
    ("Which payment methods do you accept?", "We accept these payment methods only"),
    ("Can I pay with PayPal?", "We do not accept PayPal"),
    ("How long does delivery to Tangier take?", "Tangier, Tetouan, Fes, Meknes"),
    ("Is shipping free?", "Standard delivery is free for orders of 600 MAD or more"),
    ("How much is express delivery?", "costs 49 MAD"),
    ("Can I return a product after 10 days?", "within 15 days of delivery"),
    ("Can I return opened headphones?", "opened headphones, earbuds, earphones"),
    ("How long is the warranty on a laptop?", "Smartphones, laptops, tablets and monitors: 24"),
    ("What does the warranty cover?", "The warranty covers manufacturing defects"),
    ("How do I cancel my order?", "cancelled free of charge until it leaves the warehouse"),
    ("Can I pay in installments?", "available for orders and store purchases of 1,500 MAD or more"),
    ("Where are your stores in Casablanca?", "Zerktouni"),
    ("How do I get my money back after a return?", "refunded to the same card"),
]


def test_knowledge_base_is_embedded():
    conn = get_conn()
    total, missing = conn.execute(
        "SELECT count(*), count(*) FILTER (WHERE embedding IS NULL) FROM document_chunks"
    ).fetchone()
    conn.close()
    assert total > 0, "document_chunks is empty: run python -m app.ingestion.ingest_folder data/knowledge_base --keep"
    assert missing == 0, f"{missing} chunks have no embedding: run app.retrieval.embeddings"


@pytest.mark.parametrize("question,expected", CASES, ids=[q for q, _ in CASES])
def test_right_chunk_in_top3(question, expected):
    results = search(question)
    contents = [text for text, _ in results]
    assert any(expected in text for text in contents), (
        f"{expected!r} not in top 3:\n" + "\n---\n".join(contents)
    )
