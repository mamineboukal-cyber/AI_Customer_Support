"""conversations.mode: who answers the customer (the bot, or the support team)

Revision ID: 0013_conversation_mode
Revises: 0012_inquiry_message
Create Date: 2026-12-10

Each conversation is in one of three modes (the rules are in app/rag/handoff.py):

- 'bot': the bot answers (every conversation starts here);
- 'waiting_human': the bot handed the conversation off and stays silent until a team
  member writes or the wait runs out;
- 'human': a team member is replying; the bot stays silent until they have been
  inactive long enough.

Upgrade:
- mode VARCHAR(20) NOT NULL DEFAULT 'bot', CHECK conversations_mode_check IN ('bot',
  'waiting_human', 'human'). Backfill: none needed, the default makes every existing
  conversation 'bot';
- mode_updated_at TIMESTAMPTZ NULL: the time of the last admin-relevant activity (the
  handoff, or the team's last message). NULL for conversations that never left 'bot';
- the settings row waiting_human_notice (kind 'ui'): the reply the customer gets while
  the bot is silent. The default is copied (not imported) so this revision never
  changes after the fact; tests check that it matches app/settings.py.

Downgrade deletes the waiting_human_notice row (and an edited value) and drops the
CHECK and both columns: every conversation's mode and its time are lost (the
conversations and their messages stay).
"""
from alembic import op
import sqlalchemy as sa

revision = "0013_conversation_mode"
down_revision = "0012_inquiry_message"
branch_labels = None
depends_on = None

DEFAULTS = [
    ("waiting_human_notice", "ui",
     "Thanks, your conversation has been passed to our support team. They reply here when "
     "they are available, during support hours. You can also start a new chat at any time."),
]


def upgrade():
    op.add_column(
        "conversations",
        sa.Column("mode", sa.String(20), nullable=False, server_default="bot"),
    )
    op.add_column(
        "conversations",
        sa.Column("mode_updated_at", sa.TIMESTAMP(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        "conversations_mode_check", "conversations",
        "mode IN ('bot', 'waiting_human', 'human')",
    )
    settings = sa.table(
        "settings", sa.column("key", sa.String), sa.column("kind", sa.String),
        sa.column("value", sa.Text),
    )
    op.bulk_insert(settings, [{"key": k, "kind": kind, "value": v} for k, kind, v in DEFAULTS])


def downgrade():
    op.execute(
        sa.text("DELETE FROM settings WHERE key = :key").bindparams(key=DEFAULTS[0][0])
    )
    op.drop_constraint("conversations_mode_check", "conversations", type_="check")
    op.drop_column("conversations", "mode_updated_at")
    op.drop_column("conversations", "mode")
