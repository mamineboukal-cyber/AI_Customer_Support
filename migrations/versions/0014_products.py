"""products: the store's catalog as rows, not text

Revision ID: 0014_products
Revises: 0013_conversation_mode
Create Date: 2026-12-11

Prices, stock and warranties are exact facts that change often. Kept in a table, the bot
reads them with a lookup tool (app/catalog.py) instead of finding them by similarity in
the documents, and a stock change is one UPDATE instead of a re-ingested document.
data/catalog/products.csv is the source of truth: `python -m app.catalog` loads it.

- sku is the product's code (X1, K1...): unique, upper case;
- price_mad, stock and warranty_months are whole numbers, never negative;
- updated_at is set on insert and by the loader on every change.

The products document of the seed knowledge base (source_name 'products', with its
chunks) is deleted: its facts now live in the table, and a second, stale copy in the
documents would let search_documents contradict the catalog.

Downgrade drops the table: the catalog is reloaded from the CSV file. The products
document is not restored (it is in git history, data/knowledge_base/products.md).
"""
import sqlalchemy as sa
from alembic import op

revision = "0014_products"
down_revision = "0013_conversation_mode"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "products",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("sku", sa.String(20), nullable=False, unique=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("category", sa.Text, nullable=False),
        sa.Column("price_mad", sa.Integer, nullable=False),
        sa.Column("stock", sa.Integer, nullable=False),
        sa.Column("color", sa.Text, nullable=False),
        sa.Column("warranty_months", sa.Integer, nullable=False),
        sa.Column("description", sa.Text, nullable=False, server_default=""),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("sku = upper(sku) AND sku <> ''", name="products_sku_check"),
        sa.CheckConstraint(
            "price_mad >= 0 AND stock >= 0 AND warranty_months >= 0",
            name="products_numbers_check",
        ),
    )
    op.create_index("products_category_idx", "products", ["category"])
    op.execute(
        "DELETE FROM document_chunks WHERE document_id IN "
        "(SELECT id FROM documents WHERE source_name = 'products')"
    )
    op.execute("DELETE FROM documents WHERE source_name = 'products'")


def downgrade():
    op.drop_table("products")
