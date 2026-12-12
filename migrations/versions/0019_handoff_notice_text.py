"""The default handoff notice says the support team now has the conversation

Revision ID: 0019_handoff_notice_text
Revises: 0018_store_about
Create Date: 2026-12-12

Since 0013 a handoff puts the conversation in 'waiting_human': the bot stays silent
until the team writes or the wait runs out. The old default ("You can ask me something
else, or start a new chat") invited the customer to ask the bot, which then would not
answer. The new default says the conversation went to the support team; the waiting
notice, shown with it on the chat page, says when they reply. The row is changed only
while it still holds the old default: a text the admin wrote is kept. Both texts are
copied (not imported) so this revision never changes after the fact; tests check NEW
against app/settings.py.
"""
import sqlalchemy as sa
from alembic import op

revision = "0019_handoff_notice_text"
down_revision = "0018_store_about"
branch_labels = None
depends_on = None

OLD = "Sorry, I could not answer that. You can ask me something else, or start a new chat."
NEW = "Sorry, I can't help with that here. I've passed your conversation to our support team."
# (key, kind, new default) for tests/test_settings.py
UPDATED_DEFAULTS = [("handoff_notice", "ui", NEW)]

settings = sa.table("settings", sa.column("key", sa.String), sa.column("value", sa.Text))


def _replace(old, new):
    op.execute(
        settings.update()
        .where(settings.c.key == "handoff_notice", settings.c.value == old)
        .values(value=new)
    )


def upgrade():
    _replace(OLD, NEW)


def downgrade():
    _replace(NEW, OLD)
