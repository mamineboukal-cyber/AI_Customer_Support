"""document_chunks: a keyword index next to the vector one, and an HNSW vector index

Revision ID: 0016_hybrid_search_indexes
Revises: 0015_embedding_model
Create Date: 2026-12-11

search() (app/rag/search.py) combines two searches: the vector one finds the same
meaning in other words, the keyword one finds exact words that vectors blur (a product
code, a city, "PayPal").

- content_tsv: a generated column, to_tsvector('simple', content). 'simple' lowercases
  and keeps every word as written, in any language (no English stemming, no stop
  words), since the documents and saved answers are not all English. Postgres keeps it
  up to date on every insert and update.
- document_chunks_content_tsv_idx: GIN index on it.
- document_chunks_embedding_hnsw_idx: HNSW index on the embedding (cosine distance,
  the <=> operator search uses). Without an index every search reads every chunk; HNSW
  stays fast as the knowledge base grows, and needs no training data, unlike IVFFlat.

Downgrade drops the two indexes and the column; no data is lost.
"""
from alembic import op

revision = "0016_hybrid_search_indexes"
down_revision = "0015_embedding_model"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "ALTER TABLE document_chunks ADD COLUMN content_tsv tsvector "
        "GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED"
    )
    op.execute(
        "CREATE INDEX document_chunks_content_tsv_idx ON document_chunks USING gin (content_tsv)"
    )
    op.execute(
        "CREATE INDEX document_chunks_embedding_hnsw_idx ON document_chunks "
        "USING hnsw (embedding vector_cosine_ops)"
    )


def downgrade():
    op.execute("DROP INDEX document_chunks_embedding_hnsw_idx")
    op.execute("DROP INDEX document_chunks_content_tsv_idx")
    op.execute("ALTER TABLE document_chunks DROP COLUMN content_tsv")
