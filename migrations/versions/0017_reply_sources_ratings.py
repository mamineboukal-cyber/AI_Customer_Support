"""message_sources (what each bot reply was built from) and messages.rating (the
customer's thumbs up or down)

Revision ID: 0017_reply_sources_ratings
Revises: 0016_hybrid_search_indexes
Create Date: 2026-12-11

message_sources: one row per source the bot was given before it wrote a reply: a
document chunk, an admin's saved answer, or a product from the catalog
(app/rag/sources.py). The source's name and text are COPIED, not referenced: the
knowledge base is re-ingested and its chunks deleted and re-created, and the dashboard
must still show what the reply was really built from. chunk_id keeps the chunk's id of
the time, for reference only (no foreign key, for the same reason).
- message_id: ON DELETE CASCADE, like messages from their conversation.
- score: the Reciprocal Rank Fusion score of the hybrid search (rank-based, higher is
  better); similarity: the cosine similarity of the chunk's vector to the search query
  (-1 to 1). Both NULL for a product (the catalog lookup scores in Python).
- query: the search or lookup query the model wrote.

messages.rating: 1 (thumbs up), -1 (thumbs down) or NULL (not rated), and rated_at.
One rating per reply, changeable; only a bot reply (an assistant message not written
by an admin) can carry one (CHECK).

Downgrade drops message_sources and both columns: the sources and ratings are lost
(the messages stay).
"""
import sqlalchemy as sa
from alembic import op

revision = "0017_reply_sources_ratings"
down_revision = "0016_hybrid_search_indexes"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "message_sources",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column(
            "message_id",
            sa.BigInteger,
            sa.ForeignKey("messages.id", ondelete="CASCADE", name="message_sources_message_id_fkey"),
            nullable=False,
        ),
        sa.Column("position", sa.SmallInteger, nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("query", sa.Text, nullable=True),
        sa.Column("score", sa.Float, nullable=True),
        sa.Column("similarity", sa.Float, nullable=True),
        sa.Column("chunk_id", sa.BigInteger, nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("kind IN ('document', 'saved_answer', 'product')",
                           name="message_sources_kind_check"),
        sa.UniqueConstraint("message_id", "position", name="message_sources_position_key"),
    )

    op.add_column("messages", sa.Column("rating", sa.SmallInteger, nullable=True))
    op.add_column("messages", sa.Column("rated_at", sa.TIMESTAMP(timezone=True), nullable=True))
    op.create_check_constraint(
        "messages_rating_check", "messages",
        "rating IS NULL OR (rating IN (-1, 1) AND role = 'assistant' AND NOT by_admin)",
    )
    # the satisfaction rate and the knowledge gaps read rated replies by time
    op.create_index(
        "messages_rated_at_idx", "messages", ["rated_at"],
        postgresql_where=sa.text("rating IS NOT NULL"),
    )


def downgrade():
    op.drop_index("messages_rated_at_idx", table_name="messages")
    op.drop_constraint("messages_rating_check", "messages", type_="check")
    op.drop_column("messages", "rated_at")
    op.drop_column("messages", "rating")
    op.drop_table("message_sources")
