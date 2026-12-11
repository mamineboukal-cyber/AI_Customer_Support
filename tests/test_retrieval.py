"""Retrieval checks with no Gemini call. Needs the real DB migrated (alembic upgrade head)
and seeded (python -m app.ingestion.ingest_folder data/knowledge_base --keep).
Product facts (prices, stock, colors, warranties) are in the catalog: tests/test_catalog.py."""
import pytest

from app.embeddings.embedding import get_conn
from app.rag.search import search

PAYMENT = "cash on delivery\nor credit/debit card"

CASES = [
    ("Can I pay with cash on delivery?", PAYMENT),
    ("Which payment methods do you accept?", PAYMENT),
    ("Can I pay by card?", PAYMENT),
    ("How long does delivery to Tangier take?", "Tangier: 2–3 business days"),
    ("Is shipping free?", "Free shipping is available for orders above 500 MAD"),
    ("Can I return a product after 10 days?", "within 14 days"),
    ("Can I return opened headphones?", "Opened headphones cannot be returned"),
    ("What does the warranty cover?", "The warranty covers manufacturing defects"),
    ("How do I cancel my order?", "changed or cancelled free of charge"),
]


def test_knowledge_base_is_embedded():
    conn = get_conn()
    total, missing = conn.execute(
        "SELECT count(*), count(*) FILTER (WHERE embedding IS NULL) FROM document_chunks"
    ).fetchone()
    conn.close()
    assert total > 0, "document_chunks is empty: run python -m app.ingestion.ingest_folder data/knowledge_base --keep"
    assert missing == 0, f"{missing} chunks have no embedding: run app.embeddings.embedding"


@pytest.mark.parametrize("question,expected", CASES, ids=[q for q, _ in CASES])
def test_right_chunk_in_top3(question, expected):
    results = search(question)
    contents = [text for text, _ in results]
    assert any(expected in text for text in contents), (
        f"{expected!r} not in top 3:\n" + "\n---\n".join(contents)
    )
