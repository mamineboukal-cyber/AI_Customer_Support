"""messages.by_admin: mark the messages a team member sent

Revision ID: 0011_admin_messages
Revises: 0010_saved_answers
Create Date: 2026-12-10

A message sent by an admin (today: the delivered answer to an inquiry) stays an
ordinary assistant message (role 'assistant', reply_kind 'normal'): the customer page
only shows polled messages whose role is "assistant", so a new role would hide them.
by_admin marks which of those were written by a person:

- by_admin BOOLEAN NOT NULL DEFAULT false, so every existing and every bot message is
  false without being touched;
- CHECK messages_by_admin_check: NOT by_admin OR role = 'assistant' (only assistant
  messages can be admin messages). The column is not tied to inquiries: later admin
  messages come from other routes.

Backfill: app.rag.admin_answers._store inserts the delivered reply in the same
transaction that sets admin_inquiries.delivered_at = now(), so the message's
created_at equals delivered_at exactly. Only assistant, reply_kind 'normal' messages
whose (conversation_id, created_at) equals a delivered inquiry's (conversation_id,
delivered_at) are marked. Nothing else is: a bot reply in the same conversation stays
false.

Downgrade drops the column and its CHECK; the marking is lost (the messages stay).
"""
from alembic import op
import sqlalchemy as sa

revision = "0011_admin_messages"
down_revision = "0010_saved_answers"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "messages",
        sa.Column("by_admin", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.execute(
        "UPDATE messages m SET by_admin = true "
        "FROM admin_inquiries i "
        "WHERE i.delivered_at IS NOT NULL "
        "AND m.conversation_id = i.conversation_id "
        "AND m.created_at = i.delivered_at "
        "AND m.role = 'assistant' AND m.reply_kind = 'normal'"
    )
    op.create_check_constraint(
        "messages_by_admin_check", "messages", "NOT by_admin OR role = 'assistant'"
    )


def downgrade():
    op.drop_constraint("messages_by_admin_check", "messages", type_="check")
    op.drop_column("messages", "by_admin")
