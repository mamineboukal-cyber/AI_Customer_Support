"""reports: one saved weekly report per week

Revision ID: 0009_reports
Revises: 0008_settings
Create Date: 2026-12-09

The weekly report (app/reports.py) groups the topics customers asked about that the
bot could not answer, and counts them. `data` holds the whole report; week_start is
unique, so there is one report per week (regenerating it replaces the row).
week_end is the Sunday of that week (CHECK: week_start + 6 days).

Downgrade drops the table and every saved report.
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0009_reports"
down_revision = "0008_settings"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "reports",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), nullable=False),
        sa.Column("week_start", sa.Date, nullable=False),
        sa.Column("week_end", sa.Date, nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("data", postgresql.JSONB, nullable=False),
        sa.PrimaryKeyConstraint("id", name="reports_pkey"),
        sa.UniqueConstraint("week_start", name="reports_week_start_key"),
        sa.CheckConstraint("week_end = week_start + 6", name="reports_week_end_check"),
    )


def downgrade():
    op.drop_table("reports")
