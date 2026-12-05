"""settings: key/value texts for the chat page ("ui") and facts the bot is given ("store")

Revision ID: 0008_settings
Revises: 0007_inquiry_delivery_error
Create Date: 2026-12-05

One row per key. The set of keys is fixed in app/settings.py: admins edit values, they
never add or delete keys. Document uploads and deletes never touch this table.
The defaults below are copied (not imported) so this revision never changes after the
fact; tests check that they match app/settings.py.

Downgrade drops the table and any edited values.
"""
from alembic import op
import sqlalchemy as sa

revision = "0008_settings"
down_revision = "0007_inquiry_delivery_error"
branch_labels = None
depends_on = None

DEFAULTS = [
    ("bot_name", "ui", "Zelli"),
    ("welcome_message", "ui", "Hi! I'm Zelli, how can I help you today?"),
    ("handoff_notice", "ui",
     "Sorry, I could not answer that. You can ask me something else, or start a new chat."),
    ("error_message", "ui",
     "Sorry, something went wrong on our side. Please try again in a moment, "
     "or start a new chat."),
    ("store_name", "store", "MoroccoTech"),
    ("store_about", "store",
     "MoroccoTech is an online electronics store in Morocco. We sell computer and "
     "audio accessories and deliver across Morocco. Questions in this chat are "
     "answered by an AI assistant."),
    ("support_hours", "store", "Monday to Friday, 09:00-18:00 (Morocco time)"),
    ("support_email", "store", "support@moroccotech.example"),
]


def upgrade():
    settings = op.create_table(
        "settings",
        sa.Column("key", sa.String(50), nullable=False),
        sa.Column("value", sa.Text, nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("key", name="settings_pkey"),
        sa.CheckConstraint("kind IN ('ui', 'store')", name="settings_kind_check"),
    )
    op.bulk_insert(settings, [{"key": k, "kind": kind, "value": v} for k, kind, v in DEFAULTS])


def downgrade():
    op.drop_table("settings")
