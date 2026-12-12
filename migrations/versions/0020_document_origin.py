"""documents.origin: who wrote the document, the seed folder or an admin upload

Revision ID: 0020_document_origin
Revises: 0019_handoff_notice_text
Create Date: 2026-12-12

The seed knowledge base (data/knowledge_base) is ingested on every start, and a
dashboard upload of a same-named file replaces a document (the name without its
extension is the identity). Without a record of who wrote the text, the next start
would put the seed file back over the admin's version. 'origin' is that record:
'seed' for text that came from data/knowledge_base, 'upload' for everything else.

Existing rows become 'upload': their origin is unknown, and the safe guess is that
nothing may overwrite them. A seed file whose text equals the stored text takes the
document back as 'seed' at the next start (app/ingestion/ingest.py).

Downgrade drops the column.
"""
import sqlalchemy as sa
from alembic import op

revision = "0020_document_origin"
down_revision = "0019_handoff_notice_text"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "documents",
        sa.Column("origin", sa.Text, server_default=sa.text("'upload'"), nullable=False),
    )
    op.create_check_constraint(
        "documents_origin_check", "documents", "origin IN ('seed', 'upload')"
    )


def downgrade():
    op.drop_constraint("documents_origin_check", "documents", type_="check")
    op.drop_column("documents", "origin")
