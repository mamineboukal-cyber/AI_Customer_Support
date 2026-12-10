"""document_chunks: a chunk can be an admin's saved answer instead of a document part

Revision ID: 0010_saved_answers
Revises: 0009_reports
Create Date: 2026-12-10

An admin may save the answer to a ledger question (unanswered_questions) as knowledge,
so the bot finds it with the same search as the documents (app/rag/saved_answers.py).
It is stored as one chunk in document_chunks, the table search() reads, tied to its
ledger question instead of a document:

- document_id becomes nullable; unanswered_question_id is new;
- exactly one of the two is set (CHECK), so a chunk is either a document part or a
  saved answer, never both or neither;
- unanswered_question_id is unique: one saved answer per question, replaced in place;
- deleting the ledger row deletes its chunk (ON DELETE CASCADE).

The Documents routes and ingestion only ever select chunks by document_id, so they
never see these rows.

Downgrade deletes the saved-answer chunks (they cannot exist without the column) and
restores document_id NOT NULL. The text stays in unanswered_questions.approved_answer,
a column that predates this migration.
"""
from alembic import op
import sqlalchemy as sa

revision = "0010_saved_answers"
down_revision = "0009_reports"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("document_chunks", "document_id", nullable=True)
    op.add_column(
        "document_chunks", sa.Column("unanswered_question_id", sa.BigInteger, nullable=True)
    )
    op.create_foreign_key(
        "document_chunks_unanswered_question_id_fkey",
        "document_chunks",
        "unanswered_questions",
        ["unanswered_question_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_unique_constraint(
        "document_chunks_unanswered_question_id_key",
        "document_chunks",
        ["unanswered_question_id"],
    )
    op.create_check_constraint(
        "document_chunks_one_source_check",
        "document_chunks",
        "(document_id IS NULL) <> (unanswered_question_id IS NULL)",
    )


def downgrade():
    op.execute("DELETE FROM document_chunks WHERE unanswered_question_id IS NOT NULL")
    op.drop_constraint("document_chunks_one_source_check", "document_chunks", type_="check")
    op.drop_constraint(
        "document_chunks_unanswered_question_id_key", "document_chunks", type_="unique"
    )
    op.drop_constraint(
        "document_chunks_unanswered_question_id_fkey", "document_chunks", type_="foreignkey"
    )
    op.drop_column("document_chunks", "unanswered_question_id")
    op.alter_column("document_chunks", "document_id", nullable=False)
