"""Schema checks: run against the throwaway test DB that conftest.py builds from empty
with `alembic upgrade head`, so every run also proves the migrations work from scratch."""
from datetime import UTC, datetime

import psycopg
import pytest
from alembic import command
from psycopg import sql

TABLES = {
    "admin_inquiries",
    "alembic_version",
    "conversations",
    "messages",
    "documents",
    "products",
    "document_chunks",
    "unanswered_questions",
    "visitors",
}


@pytest.fixture
def conn(raw_conn):
    # Not get_conn(): register_vector() fails when the extension is missing, and these
    # tests must report that as an assertion, not crash. Everything is rolled back.
    return raw_conn


def _insert_document(conn, source_name, content_hash):
    conn.execute(
        "INSERT INTO documents (title, category, content, source_name, content_hash) "
        "VALUES ('t', 'c', 'x', %s, %s)",
        (source_name, content_hash),
    )


def test_vector_extension_installed(conn):
    row = conn.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'").fetchone()
    assert row is not None


def test_embedding_column_is_vector_384(conn):
    row = conn.execute(
        "SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
        "WHERE attrelid = to_regclass('public.document_chunks') AND attname = 'embedding'"
    ).fetchone()
    assert row == ("vector(384)",)


def test_all_tables_exist(conn):
    rows = conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'").fetchall()
    assert TABLES <= {r[0] for r in rows}


def test_documents_source_name_unique(conn):
    _insert_document(conn, "_test_dup.md", "a" * 64)
    with pytest.raises(psycopg.errors.UniqueViolation):
        _insert_document(conn, "_test_dup.md", "b" * 64)


def test_documents_content_hash_not_null(conn):
    with pytest.raises(psycopg.errors.NotNullViolation):
        _insert_document(conn, "_test_nohash.md", None)


def test_documents_source_name_must_be_lowercase(conn):
    with pytest.raises(psycopg.errors.CheckViolation):
        _insert_document(conn, "Mixed.md", "a" * 64)


def _rows_at_0003(conn, migrate, names):
    migrate(command.downgrade, "0003_source_name_lowercase")
    for name in names:
        _insert_document(conn, name, "a" * 64)


# db: autocommit (an open transaction would hold a lock on documents and block the
# migrate fixture's cleanup) and starts from empty tables (other tests leave rows).
def test_0004_strips_extension_from_existing_rows(db, migrate):
    _rows_at_0003(db, migrate, ["shipping.md", "price.list.v2.txt", "noext"])

    migrate(command.upgrade, "head")

    rows = db.execute("SELECT source_name FROM documents ORDER BY source_name").fetchall()
    assert [r[0] for r in rows] == ["noext", "price.list.v2", "shipping"]


def test_0004_refuses_rows_that_would_merge(db, migrate):
    _rows_at_0003(db, migrate, ["shipping.md", "shipping.txt"])

    with pytest.raises(Exception, match="shipping.md, shipping.txt"):
        migrate(command.upgrade, "head")


# --- 0005: admin_inquiries and conversations.phone_number ---------------------------

NOW = datetime.now(UTC)


def _conversation(conn, phone=None):
    return conn.execute(
        "INSERT INTO conversations (phone_number) VALUES (%s) RETURNING id", (phone,)
    ).fetchone()[0]


def _ledger_row(conn, text):
    return conn.execute(
        "INSERT INTO unanswered_questions (question, normalized_question) "
        "VALUES (%s, %s) RETURNING id",
        (text, text),
    ).fetchone()[0]


def _inquiry(conn, question_id, conversation_id, **cols):
    cols = {"unanswered_question_id": question_id, "conversation_id": conversation_id, **cols}
    query = sql.SQL("INSERT INTO admin_inquiries ({}) VALUES ({}) RETURNING id").format(
        sql.SQL(", ").join(map(sql.Identifier, cols)),
        sql.SQL(", ").join(sql.Placeholder() * len(cols)),
    )
    return conn.execute(query, list(cols.values())).fetchone()[0]


def _tables(conn):
    rows = conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    return {r[0] for r in rows.fetchall()}


def _column(conn, table, column):
    return conn.execute(
        "SELECT data_type, is_nullable FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = %s AND column_name = %s",
        (table, column),
    ).fetchone()


def _index_def(conn, name):
    row = conn.execute(
        "SELECT indexdef FROM pg_indexes WHERE schemaname = 'public' AND indexname = %s",
        (name,),
    ).fetchone()
    return row and row[0]


def _version(conn):
    return conn.execute("SELECT version_num FROM alembic_version").fetchone()


def test_admin_inquiry_defaults(conn):
    inquiry = _inquiry(conn, _ledger_row(conn, "q"), _conversation(conn))

    row = conn.execute(
        "SELECT status, admin_answer, answered_at, delivered_at, created_at IS NOT NULL "
        "FROM admin_inquiries WHERE id = %s",
        (inquiry,),
    ).fetchone()
    assert row == ("waiting", None, None, None, True)


@pytest.mark.parametrize(
    "cols, constraint",
    [
        # A full answer, so only the status check can fire.
        (
            {"status": "pending", "admin_answer": "x", "answered_at": NOW, "delivered_at": NOW},
            "admin_inquiries_status_check",
        ),
        ({"status": "answered", "answered_at": NOW}, "admin_inquiries_answered_check"),
        ({"status": "answered", "admin_answer": "x"}, "admin_inquiries_answered_check"),
        (
            {"status": "delivered", "answered_at": NOW, "delivered_at": NOW},
            "admin_inquiries_answered_check",
        ),
        (
            {"status": "delivered", "admin_answer": "x", "answered_at": NOW},
            "admin_inquiries_delivered_check",
        ),
    ],
    ids=[
        "invalid-status",
        "answered-without-admin-answer",
        "answered-without-answered-at",
        "delivered-without-admin-answer",
        "delivered-without-delivered-at",
    ],
)
def test_admin_inquiry_rejects(conn, cols, constraint):
    question, conversation = _ledger_row(conn, "q"), _conversation(conn)

    with pytest.raises(psycopg.errors.CheckViolation) as excinfo:
        _inquiry(conn, question, conversation, **cols)
    assert excinfo.value.diag.constraint_name == constraint


def test_admin_inquiry_accepts_valid_answered_and_delivered(conn):
    question = _ledger_row(conn, "q")
    _inquiry(conn, question, _conversation(conn),
             status="answered", admin_answer="x", answered_at=NOW)
    _inquiry(conn, question, _conversation(conn),
             status="delivered", admin_answer="x", answered_at=NOW, delivered_at=NOW)


def test_admin_inquiry_duplicate_pair_rejected(conn):
    q1, q2 = _ledger_row(conn, "q1"), _ledger_row(conn, "q2")
    c1, c2 = _conversation(conn), _conversation(conn)
    _inquiry(conn, q1, c1)
    _inquiry(conn, q1, c2)  # same question, another conversation
    _inquiry(conn, q2, c1)  # same conversation, another question

    with pytest.raises(psycopg.errors.UniqueViolation) as excinfo:
        _inquiry(conn, q1, c1)
    assert excinfo.value.diag.constraint_name == "admin_inquiries_question_conversation_key"


def test_deleting_conversation_cascades_to_inquiries(conn):
    question = _ledger_row(conn, "q")
    gone, kept = _conversation(conn), _conversation(conn)
    _inquiry(conn, question, gone)
    kept_inquiry = _inquiry(conn, question, kept)

    conn.execute("DELETE FROM conversations WHERE id = %s", (gone,))

    rows = conn.execute(
        "SELECT id FROM admin_inquiries WHERE unanswered_question_id = %s", (question,)
    ).fetchall()
    assert rows == [(kept_inquiry,)]
    assert conn.execute(
        "SELECT 1 FROM unanswered_questions WHERE id = %s", (question,)
    ).fetchone() == (1,)


def test_deleting_ledger_row_with_inquiry_is_restricted(conn):
    question = _ledger_row(conn, "q")
    _inquiry(conn, question, _conversation(conn))

    with pytest.raises(psycopg.errors.ForeignKeyViolation) as excinfo:
        conn.execute("DELETE FROM unanswered_questions WHERE id = %s", (question,))
    assert excinfo.value.diag.constraint_name == "admin_inquiries_unanswered_question_id_fkey"


def test_deleting_ledger_row_without_inquiries_works(conn):
    question = _ledger_row(conn, "q")

    cur = conn.execute("DELETE FROM unanswered_questions WHERE id = %s", (question,))
    assert cur.rowcount == 1


def test_conversations_phone_number(conn):
    assert _column(conn, "conversations", "phone_number") == ("text", "YES")
    index = _index_def(conn, "idx_conversations_phone_number")
    assert index is not None and "UNIQUE" not in index
    # The same customer can have several conversations.
    _conversation(conn, "+212600000000")
    _conversation(conn, "+212600000000")


def test_admin_inquiries_indexes(conn):
    assert "(status)" in _index_def(conn, "idx_admin_inquiries_status")
    assert "(conversation_id)" in _index_def(conn, "idx_admin_inquiries_conversation_id")


def _has_0005(conn):
    return (
        "admin_inquiries" in _tables(conn),
        _column(conn, "conversations", "phone_number") is not None,
        _index_def(conn, "idx_conversations_phone_number") is not None,
    )


# db: autocommit, so no open transaction holds a lock while the migrations run DDL.
def test_0005_up_down_up_from_empty(db, migrate):
    migrate(command.downgrade, "base")
    assert _tables(db) == {"alembic_version"}

    migrate(command.upgrade, "0005_admin_inquiries")
    assert _has_0005(db) == (True, True, True)
    assert _version(db) == ("0005_admin_inquiries",)

    migrate(command.downgrade, "0004_source_name_stem")
    assert _has_0005(db) == (False, False, False)
    assert {"conversations", "unanswered_questions"} <= _tables(db)
    assert _version(db) == ("0004_source_name_stem",)

    migrate(command.upgrade, "0005_admin_inquiries")
    assert _has_0005(db) == (True, True, True)
    assert _version(db) == ("0005_admin_inquiries",)


# --- 0006: visitors, conversations.visitor_id, messages.reply_kind ------------------

# The texts migration 0006 backfills from, frozen there on purpose: when the app's
# messages are reworded later, the migration (and so this test) must not change.
HANDOFF_0006 = "I don't know. Let me connect you to a human agent."
ERROR_0006 = "Sorry, we are having a technical problem. Let me connect you to a human agent."


def _message(conn, conversation_id, role, content, kind=None):
    return conn.execute(
        "INSERT INTO messages (conversation_id, role, content, reply_kind) "
        "VALUES (%s, %s, %s, %s) RETURNING id",
        (conversation_id, role, content, kind),
    ).fetchone()[0]


def test_visitor_defaults(conn):
    visitor_id, created_at = conn.execute(
        "INSERT INTO visitors DEFAULT VALUES RETURNING id, created_at"
    ).fetchone()
    assert visitor_id is not None and created_at is not None


def test_conversation_visitor_is_optional_and_set_null_on_delete(conn):
    assert _column(conn, "conversations", "visitor_id") == ("uuid", "YES")
    assert "(visitor_id)" in _index_def(conn, "idx_conversations_visitor_id")
    visitor = conn.execute("INSERT INTO visitors DEFAULT VALUES RETURNING id").fetchone()[0]
    linked = conn.execute(
        "INSERT INTO conversations (visitor_id) VALUES (%s) RETURNING id", (visitor,)
    ).fetchone()[0]
    _conversation(conn)  # no visitor: allowed

    conn.execute("DELETE FROM visitors WHERE id = %s", (visitor,))

    assert conn.execute(
        "SELECT visitor_id FROM conversations WHERE id = %s", (linked,)
    ).fetchone() == (None,)


def test_conversation_visitor_must_exist(conn):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        conn.execute(
            "INSERT INTO conversations (visitor_id) VALUES (gen_random_uuid())"
        )


@pytest.mark.parametrize("kind", ["normal", "inquiry", "handoff", "error"])
def test_assistant_message_accepts_each_reply_kind(conn, kind):
    _message(conn, _conversation(conn), "assistant", "x", kind)


@pytest.mark.parametrize(
    "role, kind, constraint",
    [
        ("assistant", None, "messages_reply_kind_role_check"),
        ("user", "normal", "messages_reply_kind_role_check"),
        ("system", "handoff", "messages_reply_kind_role_check"),
        ("assistant", "unknown", "messages_reply_kind_check"),
        ("assistant", "Normal", "messages_reply_kind_check"),
    ],
)
def test_reply_kind_rejects(conn, role, kind, constraint):
    conversation_id = _conversation(conn)
    with pytest.raises(psycopg.errors.CheckViolation) as e:
        _message(conn, conversation_id, role, "x", kind)
    assert e.value.diag.constraint_name == constraint


def _has_0006(conn):
    return (
        "visitors" in _tables(conn),
        _column(conn, "conversations", "visitor_id") is not None,
        _column(conn, "messages", "reply_kind") is not None,
    )


def test_0006_backfills_existing_rows_and_goes_down_and_up(db, migrate):
    db.execute(
        "TRUNCATE visitors, conversations, messages, admin_inquiries, unanswered_questions, document_chunks "
        "RESTART IDENTITY CASCADE"
    )
    migrate(command.downgrade, "0005_admin_inquiries")
    assert _has_0006(db) == (False, False, False)
    # Rows as the app wrote them before 0006 (no reply_kind column yet).
    conversation_id = _conversation(db)
    for role, content in [
        ("user", "Is the K1 in stock?"),
        ("assistant", "Yes, 8 in stock."),
        ("user", "i love you"),
        ("assistant", HANDOFF_0006),
        ("user", "price?"),
        ("assistant", ERROR_0006),
        ("assistant", "We will check and come back to you."),
        ("system", HANDOFF_0006),
    ]:
        db.execute(
            "INSERT INTO messages (conversation_id, role, content) VALUES (%s, %s, %s)",
            (conversation_id, role, content),
        )

    migrate(command.upgrade, "0006_visitors_reply_kind")

    assert _has_0006(db) == (True, True, True)
    assert db.execute("SELECT role, reply_kind FROM messages ORDER BY id").fetchall() == [
        ("user", None),
        ("assistant", "normal"),
        ("user", None),
        ("assistant", "handoff"),
        ("user", None),
        ("assistant", "error"),
        ("assistant", "normal"),  # a past inquiry promise cannot be recognised
        ("system", None),
    ]
    assert db.execute("SELECT visitor_id FROM conversations").fetchall() == [(None,)]

    migrate(command.downgrade, "0005_admin_inquiries")
    assert _has_0006(db) == (False, False, False)
    assert _version(db) == ("0005_admin_inquiries",)
    assert db.execute("SELECT count(*) FROM messages").fetchone() == (8,)  # rows kept

    migrate(command.upgrade, "0006_visitors_reply_kind")
    assert _has_0006(db) == (True, True, True)
    assert _version(db) == ("0006_visitors_reply_kind",)
    db.execute("TRUNCATE visitors, conversations, messages RESTART IDENTITY CASCADE")


# --- 0007: admin_inquiries.delivery_error ------------------------------------------

@pytest.mark.parametrize(
    "cols, ok",
    [
        ({"status": "answered", "admin_answer": "a", "answered_at": NOW, "delivery_error": "why"}, True),
        ({"status": "answered", "admin_answer": "a", "answered_at": NOW}, True),
        ({"status": "waiting", "delivery_error": "why"}, False),
        ({"status": "delivered", "admin_answer": "a", "answered_at": NOW,
          "delivered_at": NOW, "delivery_error": "why"}, False),
    ],
)
def test_delivery_error_only_on_answered_inquiries(conn, cols, ok):
    question_id, conversation_id = _ledger_row(conn, "q"), _conversation(conn)
    if ok:
        _inquiry(conn, question_id, conversation_id, **cols)
        return
    with pytest.raises(psycopg.errors.CheckViolation) as e:
        _inquiry(conn, question_id, conversation_id, **cols)
    assert e.value.diag.constraint_name == "admin_inquiries_delivery_error_check"


def test_0007_down_and_up_keeps_inquiries(db, migrate):
    db.execute(
        "TRUNCATE visitors, conversations, messages, admin_inquiries, unanswered_questions, document_chunks "
        "RESTART IDENTITY CASCADE"
    )
    _inquiry(db, _ledger_row(db, "q"), _conversation(db), status="answered",
             admin_answer="a", answered_at=NOW, delivery_error="why")

    migrate(command.downgrade, "0006_visitors_reply_kind")
    assert _column(db, "admin_inquiries", "delivery_error") is None
    assert db.execute("SELECT status FROM admin_inquiries").fetchall() == [("answered",)]

    migrate(command.upgrade, "0007_inquiry_delivery_error")
    assert _column(db, "admin_inquiries", "delivery_error") == ("text", "YES")
    assert db.execute("SELECT delivery_error FROM admin_inquiries").fetchall() == [(None,)]
    db.execute("TRUNCATE visitors, conversations, messages, admin_inquiries, unanswered_questions, document_chunks CASCADE")


# --- 0010: document_chunks.unanswered_question_id (saved answers) -------------------

def _chunk(conn, document_id=None, question_id=None, content="x"):
    return conn.execute(
        "INSERT INTO document_chunks (document_id, unanswered_question_id, content) "
        "VALUES (%s, %s, %s) RETURNING id",
        (document_id, question_id, content),
    ).fetchone()[0]


def _document_id(conn, name="doc"):
    _insert_document(conn, name, "0" * 64)
    return conn.execute("SELECT id FROM documents WHERE source_name = %s", (name,)).fetchone()[0]


def test_saved_answer_columns(conn):
    assert _column(conn, "document_chunks", "document_id") == ("integer", "YES")
    assert _column(conn, "document_chunks", "unanswered_question_id") == ("bigint", "YES")
    # a document part and a saved answer can both be stored
    _chunk(conn, document_id=_document_id(conn))
    _chunk(conn, question_id=_ledger_row(conn, "q"))


@pytest.mark.parametrize("both", [True, False])
def test_chunk_is_a_document_part_or_a_saved_answer_never_both_or_neither(conn, both):
    document_id = _document_id(conn)
    question_id = _ledger_row(conn, "q")
    with pytest.raises(psycopg.errors.CheckViolation) as e:
        if both:
            _chunk(conn, document_id=document_id, question_id=question_id)
        else:
            _chunk(conn)
    assert e.value.diag.constraint_name == "document_chunks_one_source_check"


def test_one_saved_answer_chunk_per_question(conn):
    question_id = _ledger_row(conn, "q")
    _chunk(conn, question_id=question_id)
    with pytest.raises(psycopg.errors.UniqueViolation) as e:
        _chunk(conn, question_id=question_id)
    assert e.value.diag.constraint_name == "document_chunks_unanswered_question_id_key"


def test_saved_answer_chunk_needs_an_existing_question(conn):
    with pytest.raises(psycopg.errors.ForeignKeyViolation) as e:
        _chunk(conn, question_id=10**12)
    assert e.value.diag.constraint_name == "document_chunks_unanswered_question_id_fkey"


def test_deleting_the_question_deletes_its_saved_answer_chunk(conn):
    question_id = _ledger_row(conn, "q")
    _chunk(conn, question_id=question_id)
    conn.execute("DELETE FROM unanswered_questions WHERE id = %s", (question_id,))
    assert conn.execute(
        "SELECT count(*) FROM document_chunks WHERE unanswered_question_id = %s", (question_id,)
    ).fetchone() == (0,)


def test_0010_down_drops_saved_answers_keeps_documents_and_goes_up(db, migrate):
    db.execute(
        "TRUNCATE visitors, conversations, messages, admin_inquiries, unanswered_questions, "
        "document_chunks, documents RESTART IDENTITY CASCADE"
    )
    document_id = _document_id(db)
    _chunk(db, document_id=document_id, content="a document part")
    question_id = _ledger_row(db, "q")
    db.execute(
        "UPDATE unanswered_questions SET status = 'resolved', approved_answer = 'a' WHERE id = %s",
        (question_id,),
    )
    _chunk(db, question_id=question_id, content="a saved answer")

    migrate(command.downgrade, "0009_reports")
    assert _version(db) == ("0009_reports",)
    assert _column(db, "document_chunks", "unanswered_question_id") is None
    assert _column(db, "document_chunks", "document_id") == ("integer", "NO")
    assert db.execute("SELECT content FROM document_chunks").fetchall() == [("a document part",)]
    # the text itself stays in the ledger (approved_answer predates 0010)
    assert db.execute("SELECT status, approved_answer FROM unanswered_questions").fetchall() == [
        ("resolved", "a")
    ]

    migrate(command.upgrade, "0010_saved_answers")
    assert _version(db) == ("0010_saved_answers",)
    assert _column(db, "document_chunks", "unanswered_question_id") == ("bigint", "YES")
    assert _column(db, "document_chunks", "document_id") == ("integer", "YES")
    _chunk(db, question_id=question_id)
    db.execute(
        "TRUNCATE visitors, conversations, messages, admin_inquiries, unanswered_questions, "
        "document_chunks, documents RESTART IDENTITY CASCADE"
    )


# ------------------------------------------------------------ 0011: messages.by_admin

def test_by_admin_defaults_to_false_and_only_assistant_messages_can_be_marked(conn):
    cid = _conversation(conn)
    mid = _message(conn, cid, "assistant", "hi", "normal")
    assert conn.execute("SELECT by_admin FROM messages WHERE id = %s", (mid,)).fetchone() == (False,)
    conn.execute("UPDATE messages SET by_admin = true WHERE id = %s", (mid,))  # accepted
    user = _message(conn, cid, "user", "hello")
    with pytest.raises(psycopg.errors.CheckViolation, match="messages_by_admin_check"):
        conn.execute("UPDATE messages SET by_admin = true WHERE id = %s", (user,))


def test_0011_backfills_only_delivered_admin_replies_and_goes_down_and_up(db, migrate):
    db.execute(
        "TRUNCATE visitors, conversations, messages, admin_inquiries, unanswered_questions, "
        "document_chunks, documents RESTART IDENTITY CASCADE"
    )
    migrate(command.downgrade, "0010_saved_answers")
    assert _column(db, "messages", "by_admin") is None
    cid = _conversation(db)
    other = _conversation(db)
    ledger = _ledger_row(db, "q")
    _message(db, cid, "user", "question")
    _message(db, cid, "assistant", "bot reply", "normal")  # a normal bot reply: not backfilled
    admin_id = _message(db, cid, "assistant", "admin reply", "normal")
    _message(db, other, "assistant", "same time, other conversation", "normal")
    _message(db, cid, "assistant", "we will check", "inquiry")
    _inquiry(db, ledger, cid, status="delivered", admin_answer="a",
             answered_at=datetime(2026, 1, 1, tzinfo=UTC),
             delivered_at=datetime(2026, 1, 1, tzinfo=UTC))
    db.execute("UPDATE messages SET created_at = %s WHERE id = %s",
               (datetime(2026, 1, 1, tzinfo=UTC), admin_id))
    db.execute("UPDATE messages SET created_at = %s WHERE content = 'same time, other conversation'",
               (datetime(2026, 1, 1, tzinfo=UTC),))

    migrate(command.upgrade, "0011_admin_messages")

    assert _version(db) == ("0011_admin_messages",)
    assert _column(db, "messages", "by_admin") == ("boolean", "NO")
    assert db.execute("SELECT content FROM messages WHERE by_admin ORDER BY id").fetchall() == [
        ("admin reply",)
    ]

    migrate(command.downgrade, "0010_saved_answers")
    assert _column(db, "messages", "by_admin") is None
    assert db.execute("SELECT count(*) FROM messages").fetchone() == (5,)

    migrate(command.upgrade, "0011_admin_messages")
    assert db.execute("SELECT content FROM messages WHERE by_admin").fetchall() == [("admin reply",)]
    db.execute(
        "TRUNCATE visitors, conversations, messages, admin_inquiries, unanswered_questions, "
        "document_chunks, documents RESTART IDENTITY CASCADE"
    )


# ------------------------------------------------------------ 0012: admin_inquiries.message_id

def test_0012_adds_the_message_link_and_goes_down_and_up(db, migrate):
    db.execute(
        "TRUNCATE visitors, conversations, messages, admin_inquiries, unanswered_questions, "
        "document_chunks, documents RESTART IDENTITY CASCADE"
    )
    cid = _conversation(db)
    mid = _message(db, cid, "user", "question")
    inquiry = _inquiry(db, _ledger_row(db, "q"), cid)

    assert _column(db, "admin_inquiries", "message_id") == ("bigint", "YES")
    assert _index_def(db, "admin_inquiries_message_id_idx")
    db.execute("UPDATE admin_inquiries SET message_id = %s WHERE id = %s", (mid, inquiry))
    db.execute("DELETE FROM messages WHERE id = %s", (mid,))  # ON DELETE SET NULL
    assert db.execute("SELECT message_id FROM admin_inquiries").fetchone() == (None,)

    migrate(command.downgrade, "0011_admin_messages")
    assert _column(db, "admin_inquiries", "message_id") is None
    assert db.execute("SELECT count(*) FROM admin_inquiries").fetchone() == (1,)

    migrate(command.upgrade, "0012_inquiry_message")
    assert _version(db) == ("0012_inquiry_message",)
    assert _column(db, "admin_inquiries", "message_id") == ("bigint", "YES")
    db.execute(
        "TRUNCATE visitors, conversations, messages, admin_inquiries, unanswered_questions, "
        "document_chunks, documents RESTART IDENTITY CASCADE"
    )


# ------------------------------------------------------------ 0013: conversations.mode

WAITING_NOTICE = (
    "Thanks, your conversation has been passed to our support team. They reply here when "
    "they are available, during support hours. You can also start a new chat at any time."
)


def test_mode_defaults_to_bot_and_only_the_three_modes_are_accepted(conn):
    cid = _conversation(conn)
    assert conn.execute(
        "SELECT mode, mode_updated_at FROM conversations WHERE id = %s", (cid,)
    ).fetchone() == ("bot", None)
    for mode in ("waiting_human", "human", "bot"):
        conn.execute("UPDATE conversations SET mode = %s WHERE id = %s", (mode, cid))
    with pytest.raises(psycopg.errors.CheckViolation, match="conversations_mode_check"):
        conn.execute("UPDATE conversations SET mode = 'admin' WHERE id = %s", (cid,))


def test_mode_is_required(conn):
    cid = _conversation(conn)
    with pytest.raises(psycopg.errors.NotNullViolation):
        conn.execute("UPDATE conversations SET mode = NULL WHERE id = %s", (cid,))


def _notice_row(db):
    return db.execute(
        "SELECT kind, value FROM settings WHERE key = 'waiting_human_notice'").fetchone()


def test_0013_old_conversations_become_bot_and_goes_down_and_up(db, migrate):
    db.execute(
        "TRUNCATE visitors, conversations, messages, admin_inquiries, unanswered_questions, "
        "document_chunks, documents RESTART IDENTITY CASCADE"
    )
    migrate(command.downgrade, "0012_inquiry_message")
    assert _column(db, "conversations", "mode") is None
    assert _column(db, "conversations", "mode_updated_at") is None
    assert _notice_row(db) is None
    old = _conversation(db)
    _message(db, old, "user", "hello")

    migrate(command.upgrade, "0013_conversation_mode")

    assert _version(db) == ("0013_conversation_mode",)
    assert _column(db, "conversations", "mode") == ("character varying", "NO")
    assert _column(db, "conversations", "mode_updated_at") == ("timestamp with time zone", "YES")
    assert db.execute("SELECT mode, mode_updated_at FROM conversations").fetchall() == [("bot", None)]
    assert _notice_row(db) == ("ui", WAITING_NOTICE)

    migrate(command.downgrade, "0012_inquiry_message")
    assert _column(db, "conversations", "mode") is None
    assert _notice_row(db) is None
    assert db.execute("SELECT count(*) FROM conversations").fetchone() == (1,)
    assert db.execute("SELECT count(*) FROM messages").fetchone() == (1,)

    migrate(command.upgrade, "0013_conversation_mode")
    assert _notice_row(db) == ("ui", WAITING_NOTICE)
    with pytest.raises(psycopg.errors.CheckViolation, match="conversations_mode_check"):
        db.execute("UPDATE conversations SET mode = 'nobody'")
    db.execute(
        "TRUNCATE visitors, conversations, messages, admin_inquiries, unanswered_questions, "
        "document_chunks, documents RESTART IDENTITY CASCADE"
    )


def _product(conn, sku="X1", price=499, stock=17):
    conn.execute(
        "INSERT INTO products (sku, name, category, price_mad, stock, color, warranty_months) "
        "VALUES (%s, 'Headphones', 'Headphones', %s, %s, 'Black', 12)",
        (sku, price, stock),
    )


@pytest.mark.parametrize("sku,price,stock,constraint", [
    ("x1", 499, 1, "products_sku_check"),
    ("", 499, 1, "products_sku_check"),
    ("X1", -1, 1, "products_numbers_check"),
    ("X1", 499, -1, "products_numbers_check"),
])
def test_products_reject(conn, sku, price, stock, constraint):
    with pytest.raises(psycopg.errors.CheckViolation, match=constraint):
        _product(conn, sku, price, stock)


def test_product_sku_is_unique(conn):
    _product(conn)
    with pytest.raises(psycopg.errors.UniqueViolation):
        _product(conn)


def test_0014_goes_down_and_up(db, migrate):
    db.execute("TRUNCATE products")
    migrate(command.downgrade, "0013_conversation_mode")
    assert db.execute("SELECT to_regclass('public.products')").fetchone() == (None,)
    migrate(command.upgrade, "0014_products")
    assert _version(db) == ("0014_products",)
    _product(db)
    assert db.execute("SELECT description, updated_at IS NOT NULL FROM products").fetchone() == (
        "", True)
    db.execute("TRUNCATE products")


def test_0015_marks_the_old_vectors_with_the_old_model_and_goes_down_and_up(db, migrate):
    db.execute("TRUNCATE document_chunks, documents RESTART IDENTITY")
    migrate(command.downgrade, "0014_products")
    assert _column(db, "document_chunks", "embedding_model") is None
    _insert_document(db, "old", "b" * 64)
    db.execute(
        "INSERT INTO document_chunks (document_id, content, chunk_index, embedding) "
        "SELECT id, 'with a vector', 0, array_fill(0.1, ARRAY[384])::vector FROM documents"
    )
    db.execute(
        "INSERT INTO document_chunks (document_id, content, chunk_index) "
        "SELECT id, 'no vector yet', 1 FROM documents"
    )

    migrate(command.upgrade, "0015_embedding_model")

    rows = db.execute(
        "SELECT content, embedding_model FROM document_chunks ORDER BY chunk_index"
    ).fetchall()
    assert rows == [("with a vector", "BAAI/bge-small-en-v1.5"), ("no vector yet", None)]
    migrate(command.downgrade, "0014_products")
    assert _column(db, "document_chunks", "embedding_model") is None
    migrate(command.upgrade, "head")
    db.execute("TRUNCATE document_chunks, documents RESTART IDENTITY")


def test_reembedding_updates_the_chunks_of_another_model(db, monkeypatch):
    from app.retrieval import embeddings as embedding

    db.execute("TRUNCATE document_chunks, documents RESTART IDENTITY")
    _insert_document(db, "old", "c" * 64)
    db.execute(
        "INSERT INTO document_chunks (document_id, content, chunk_index, embedding, "
        "embedding_model) SELECT id, 'old model', 0, array_fill(0.1, ARRAY[384])::vector, "
        "'some/old-model' FROM documents"
    )
    db.execute(
        "INSERT INTO document_chunks (document_id, content, chunk_index, embedding, "
        "embedding_model) SELECT id, 'current', 1, array_fill(0.2, ARRAY[384])::vector, %s "
        "FROM documents",
        (embedding.MODEL_NAME,),
    )
    seen = []

    def fake(texts):
        seen.extend(texts)
        return [[0.5] * 384 for _ in texts]

    monkeypatch.setattr(embedding, "embed_passages", fake)
    assert embedding.embed_chunks(db) == 1
    assert seen == ["old model"]
    assert db.execute(
        "SELECT count(*) FROM document_chunks WHERE embedding_model = %s",
        (embedding.MODEL_NAME,),
    ).fetchone() == (2,)
    db.execute("TRUNCATE document_chunks, documents RESTART IDENTITY")


def test_0016_adds_the_keyword_column_and_both_indexes_and_goes_down_and_up(db, migrate):
    def indexes():
        return {r[0] for r in db.execute(
            "SELECT indexname FROM pg_indexes WHERE tablename = 'document_chunks'"
        ).fetchall()}

    assert {"document_chunks_content_tsv_idx", "document_chunks_embedding_hnsw_idx"} <= indexes()
    db.execute("TRUNCATE document_chunks, documents RESTART IDENTITY")
    _insert_document(db, "kw", "e" * 64)
    db.execute(
        "INSERT INTO document_chunks (document_id, content, chunk_index) "
        "SELECT id, 'We do NOT accept PayPal', 0 FROM documents"
    )
    assert db.execute(
        "SELECT content_tsv @@ to_tsquery('simple', 'paypal') FROM document_chunks"
    ).fetchone() == (True,)

    migrate(command.downgrade, "0015_embedding_model")
    assert _column(db, "document_chunks", "content_tsv") is None
    assert not {"document_chunks_content_tsv_idx", "document_chunks_embedding_hnsw_idx"} & indexes()
    migrate(command.upgrade, "head")
    # the generated column is computed again for the rows already there
    assert db.execute(
        "SELECT content_tsv @@ to_tsquery('simple', 'paypal') FROM document_chunks"
    ).fetchone() == (True,)
    db.execute("TRUNCATE document_chunks, documents RESTART IDENTITY")


# ------------------------------------------------------------ 0017: reply sources and ratings

def test_0017_adds_sources_and_ratings_and_goes_down_and_up(db, migrate):
    db.execute(
        "TRUNCATE visitors, conversations, messages, admin_inquiries, unanswered_questions, "
        "document_chunks, documents RESTART IDENTITY CASCADE"
    )
    cid = _conversation(db)
    _message(db, cid, "user", "question")
    reply = _message(db, cid, "assistant", "answer", "normal")
    db.execute("UPDATE messages SET rating = 1, rated_at = now() WHERE id = %s", (reply,))
    db.execute(
        "INSERT INTO message_sources (message_id, position, kind, name, content) "
        "VALUES (%s, 0, 'document', 'Shipping', 'text')", (reply,)
    )
    assert _column(db, "messages", "rating") == ("smallint", "YES")
    assert _index_def(db, "messages_rated_at_idx")
    with pytest.raises(psycopg.errors.CheckViolation, match="message_sources_kind_check"):
        db.execute("INSERT INTO message_sources (message_id, position, kind, name, content) "
                   "VALUES (%s, 1, 'web', 'x', 'y')", (reply,))
    with pytest.raises(psycopg.errors.UniqueViolation, match="message_sources_position_key"):
        db.execute("INSERT INTO message_sources (message_id, position, kind, name, content) "
                   "VALUES (%s, 0, 'product', 'x', 'y')", (reply,))

    migrate(command.downgrade, "0016_hybrid_search_indexes")
    assert "message_sources" not in _tables(db)
    assert _column(db, "messages", "rating") is None
    assert _column(db, "messages", "rated_at") is None
    assert db.execute("SELECT count(*) FROM messages").fetchone() == (2,)

    migrate(command.upgrade, "0017_reply_sources_ratings")
    assert _version(db) == ("0017_reply_sources_ratings",)
    assert db.execute("SELECT rating FROM messages WHERE id = %s", (reply,)).fetchone() == (None,)
    with pytest.raises(psycopg.errors.CheckViolation, match="messages_rating_check"):
        db.execute("UPDATE messages SET rating = -1 WHERE role = 'user'")
    db.execute(
        "TRUNCATE visitors, conversations, messages, admin_inquiries, unanswered_questions, "
        "document_chunks, documents RESTART IDENTITY CASCADE"
    )


# ------------------------------------------------ 0020: documents.origin

def test_0020_marks_existing_documents_as_uploads_and_goes_down_and_up(db, migrate):
    db.execute("TRUNCATE document_chunks, documents RESTART IDENTITY")
    migrate(command.downgrade, "0019_handoff_notice_text")
    assert _column(db, "documents", "origin") is None
    _insert_document(db, "old", "f" * 64)

    migrate(command.upgrade, "0020_document_origin")

    assert db.execute("SELECT origin FROM documents").fetchall() == [("upload",)]
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute("UPDATE documents SET origin = 'robot'")
    migrate(command.downgrade, "0019_handoff_notice_text")
    assert _column(db, "documents", "origin") is None
    migrate(command.upgrade, "head")
    db.execute("TRUNCATE document_chunks, documents RESTART IDENTITY")
