"""admin_inquiries.delivery_error: why an answered inquiry's reply was not delivered

Revision ID: 0007_inquiry_delivery_error
Revises: 0006_visitors_reply_kind
Create Date: 2026-12-05

When the admin answers and the reply cannot be sent (model error, a reply adding
numbers, an answer that does not cover the question), the inquiry stays 'answered'.
The reason used to exist only in the answer run's output; the dashboard needs it later.
It is set only on 'answered' rows (CHECK). Rows answered before this revision have
none: their reason was never stored.

Downgrade drops the column and the stored reasons.
"""
import sqlalchemy as sa
from alembic import op

revision = "0007_inquiry_delivery_error"
down_revision = "0006_visitors_reply_kind"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("admin_inquiries", sa.Column("delivery_error", sa.Text))
    op.create_check_constraint(
        "admin_inquiries_delivery_error_check",
        "admin_inquiries",
        "delivery_error IS NULL OR status = 'answered'",
    )


def downgrade():
    # Dropping the column drops its CHECK constraint too.
    op.drop_column("admin_inquiries", "delivery_error")
