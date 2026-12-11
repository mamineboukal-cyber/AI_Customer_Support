"""admin_inquiries.message_id: the customer message that raised the inquiry

Revision ID: 0012_inquiry_message
Revises: 0011_admin_messages
Create Date: 2026-12-10

Until now the dashboard guessed which customer message raised an inquiry (the first
customer message saved at or after the inquiry's created_at). chat_turn now sets the
link after it saves the user message:

- message_id BIGINT NULL REFERENCES messages(id) ON DELETE SET NULL, with an index;
- no backfill: inquiries that exist already stay NULL and keep using the time guess.

Downgrade drops the index and the column; the links are lost (the inquiries stay).
"""
import sqlalchemy as sa
from alembic import op

revision = "0012_inquiry_message"
down_revision = "0011_admin_messages"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "admin_inquiries",
        sa.Column(
            "message_id", sa.BigInteger,
            sa.ForeignKey("messages.id", ondelete="SET NULL"), nullable=True,
        ),
    )
    op.create_index("admin_inquiries_message_id_idx", "admin_inquiries", ["message_id"])


def downgrade():
    op.drop_index("admin_inquiries_message_id_idx", table_name="admin_inquiries")
    op.drop_column("admin_inquiries", "message_id")
