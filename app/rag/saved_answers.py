"""Saved answers: an admin's answer to a ledger question (unanswered_questions), kept as
knowledge so the bot answers LATER customers who ask something similar.

One saved answer per ledger question, stored in two places that are always written in
the same transaction:
- unanswered_questions.approved_answer holds the text and the row's status becomes
  'resolved' (the CHECK there requires approved_answer for 'resolved');
- document_chunks holds ONE chunk, "Question: <the ledger question>\nAnswer: <text>",
  embedded with the same model as the documents and tied to the question by
  unanswered_question_id (migration 0010). search() reads every chunk, so the bot's
  search_documents tool finds it by meaning, like any document part.

Saving again (from the answer route or an edit) replaces that chunk in place, never
adds a second one. Removing deletes the chunk, clears approved_answer and puts the
row back to 'reviewed' (the status an answered question has without a saved answer).

record_inquiry() is not changed: a 'resolved' question still gets a waiting inquiry
when the bot raises one, so nobody is left without an answer.
"""
from app.embeddings.embedding import MODEL_NAME, embed_passages
from app.rag.memory import _connect

# The same limit as the longest store fact the bot is given (settings.store_about):
# long enough for an FAQ-style answer, short enough to stay one searchable chunk.
MAX_LENGTH = 600

LEDGER_ID_MAX = 2**63 - 1  # unanswered_questions.id is a bigint


class SavedAnswerError(ValueError):
    """A bad request: nothing was written. `reason`: empty, too_long or not_found."""

    def __init__(self, message, reason):
        super().__init__(message)
        self.reason = reason


def embed(text):
    """The chunk's vector, from the documents' embedding model (loaded on first use)."""
    return embed_passages([text])[0]


def clean(text):
    """The text to save, trimmed, or SavedAnswerError when it cannot be saved."""
    text = (text or "").strip()
    if not text:
        raise SavedAnswerError("the answer is empty", "empty")
    if len(text) > MAX_LENGTH:
        raise SavedAnswerError(
            f"the answer is {len(text)} characters: the limit for a saved answer is {MAX_LENGTH}",
            "too_long",
        )
    return text


def chunk_text(question, answer):
    """What search returns to the model: the question it answers, then the answer."""
    return f"Question: {question}\nAnswer: {answer}"


def write(conn, ledger_id, question, answer):
    """Inside the caller's transaction, with the ledger row already locked: store the
    text, mark the row 'resolved' and replace (or create) its one chunk. `answer` is
    already clean(). The embedding runs before any write, so when it fails nothing of
    this is written (and the caller's transaction rolls back)."""
    # As text with a ::vector cast: the app's connections (memory._connect) do not
    # register the pgvector type.
    vector = "[" + ",".join(repr(float(x)) for x in embed(chunk_text(question, answer))) + "]"
    conn.execute(
        "UPDATE unanswered_questions SET approved_answer = %s, status = 'resolved', "
        "reviewed_at = now() WHERE id = %s",
        (answer, ledger_id),
    )
    conn.execute(
        "INSERT INTO document_chunks "
        "(unanswered_question_id, content, chunk_index, embedding, embedding_model) "
        "VALUES (%s, %s, 0, %s::vector, %s) "
        "ON CONFLICT (unanswered_question_id) DO UPDATE "
        "SET content = EXCLUDED.content, embedding = EXCLUDED.embedding, "
        "embedding_model = EXCLUDED.embedding_model, created_at = now()",
        (ledger_id, chunk_text(question, answer), vector, MODEL_NAME),
    )


_COLUMNS = "q.id, q.question, q.approved_answer, coalesce(c.created_at, q.reviewed_at)"


def _item(row):
    return dict(zip(("ledger_id", "question", "answer", "updated_at"), row, strict=False))


def _read(conn, ledger_id):
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM unanswered_questions q "
        "LEFT JOIN document_chunks c ON c.unanswered_question_id = q.id WHERE q.id = %s",
        (ledger_id,),
    ).fetchone()
    return _item(row)


def list_saved():
    """Every saved answer, most recently saved first."""
    with _connect() as conn:
        rows = conn.execute(
            f"SELECT {_COLUMNS} FROM unanswered_questions q "
            "LEFT JOIN document_chunks c ON c.unanswered_question_id = q.id "
            "WHERE q.approved_answer IS NOT NULL "
            "ORDER BY 4 DESC NULLS LAST, q.id DESC"
        ).fetchall()
    return [_item(row) for row in rows]


def _locked_saved(conn, ledger_id):
    """The question text of a ledger row that has a saved answer, locked; else raises."""
    row = None
    if 0 < ledger_id <= LEDGER_ID_MAX:
        row = conn.execute(
            "SELECT question, approved_answer FROM unanswered_questions WHERE id = %s FOR UPDATE",
            (ledger_id,),
        ).fetchone()
    if row is None:
        raise SavedAnswerError(f"ledger question {ledger_id} does not exist", "not_found")
    if row[1] is None:
        raise SavedAnswerError(f"ledger question {ledger_id} has no saved answer", "not_found")
    return row[0]


def edit_saved(ledger_id, text):
    """Replace the saved answer's text and re-embed its chunk. Returns the saved answer."""
    answer = clean(text)
    with _connect() as conn:  # one transaction: commits at the end, rolls back on error
        question = _locked_saved(conn, ledger_id)
        write(conn, ledger_id, question, answer)
        return _read(conn, ledger_id)


def remove_saved(ledger_id):
    """Delete the chunk and clear the text; the question goes back to 'reviewed'."""
    with _connect() as conn:
        _locked_saved(conn, ledger_id)
        conn.execute("DELETE FROM document_chunks WHERE unanswered_question_id = %s", (ledger_id,))
        conn.execute(
            "UPDATE unanswered_questions SET approved_answer = NULL, status = 'reviewed', "
            "reviewed_at = now() WHERE id = %s",
            (ledger_id,),
        )
