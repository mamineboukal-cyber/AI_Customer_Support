"""The default store description follows the new knowledge base: physical stores in six
cities, and smartphones, laptops and tablets as well as accessories

Revision ID: 0018_store_about
Revises: 0017_reply_sources_ratings
Create Date: 2026-12-12

The bot is told that the store information wins over the documents, so the old default
("an online store ... computer and audio accessories") would contradict the new
knowledge base. The row is changed only while it still holds the old default: a
description the admin wrote is kept. Both texts are copied (not imported) so this
revision never changes after the fact; tests check NEW against app/settings.py.
"""
import sqlalchemy as sa
from alembic import op

revision = "0018_store_about"
down_revision = "0017_reply_sources_ratings"
branch_labels = None
depends_on = None

OLD = (
    "MoroccoTech is an online electronics store in Morocco. We sell computer and "
    "audio accessories and deliver across Morocco. Questions in this chat are "
    "answered by an AI assistant."
)
NEW = (
    "MoroccoTech is an electronics store in Morocco: a website and stores in "
    "Casablanca, Rabat, Marrakech, Tangier, Fes and Agadir. We sell smartphones, "
    "laptops, tablets and computer and audio accessories, and deliver across "
    "Morocco. Questions in this chat are answered by an AI assistant."
)
# (key, kind, new default) for tests/test_settings.py
UPDATED_DEFAULTS = [("store_about", "store", NEW)]

settings = sa.table("settings", sa.column("key", sa.String), sa.column("value", sa.Text))


def _replace(old, new):
    op.execute(
        settings.update()
        .where(settings.c.key == "store_about", settings.c.value == old)
        .values(value=new)
    )


def upgrade():
    _replace(OLD, NEW)


def downgrade():
    _replace(NEW, OLD)
