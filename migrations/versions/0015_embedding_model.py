"""document_chunks.embedding_model: which model made each vector

Revision ID: 0015_embedding_model
Revises: 0014_products
Create Date: 2026-12-11

Vectors of two models cannot be compared. Each chunk now records its model, and search
only reads the chunks of the current one (app/embeddings/embedding.py).

Upgrade adds the nullable column and fills it with BAAI/bge-small-en-v1.5 for every
chunk that has a vector: that was the only model before this revision. The app now
uses another model by default, so run `python -m app.ingestion.ingest refresh` after
upgrading: it rebuilds those chunks (start.sh and the Docker image do it).

Downgrade drops the column; the vectors stay as they are.
"""
import sqlalchemy as sa
from alembic import op

revision = "0015_embedding_model"
down_revision = "0014_products"
branch_labels = None
depends_on = None

PREVIOUS_MODEL = "BAAI/bge-small-en-v1.5"


def upgrade():
    op.add_column("document_chunks", sa.Column("embedding_model", sa.Text, nullable=True))
    op.execute(
        sa.text(
            "UPDATE document_chunks SET embedding_model = :model WHERE embedding IS NOT NULL"
        ).bindparams(model=PREVIOUS_MODEL)
    )


def downgrade():
    op.drop_column("document_chunks", "embedding_model")
