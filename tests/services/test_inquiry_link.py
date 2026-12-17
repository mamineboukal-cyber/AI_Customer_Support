"""admin_inquiries.message_id: chat_turn links an inquiry to the user message that raised
it, and the inquiry detail builds its window around that message. Throwaway test DB; the
model is replaced (no Gemini call)."""
import pytest

import app.agent.respond as rag
from app.services.admin_answers import question_detail
from tests.services.test_admin_answers import _conversation, _inquiry, _ledger


@pytest.fixture
def raise_inquiry(monkeypatch):
    monkeypatch.setattr(rag, "respond", lambda question, history=None: rag.AnswerResult(
        "We will check and come back to you.", "loyalty program"))


def _only_inquiry(db):
    return db.execute("SELECT id, message_id, unanswered_question_id FROM admin_inquiries").fetchall()


def test_chat_turn_links_the_inquiry_to_the_user_message(memory_db, raise_inquiry):
    turn = rag.chat_turn("Do you have a loyalty program?")

    assert turn.reply_kind == "inquiry"
    [(_, message_id, _)] = _only_inquiry(memory_db)
    assert message_id == turn.user_message_id
    assert memory_db.execute(
        "SELECT role FROM messages WHERE id = %s", (message_id,)).fetchone() == ("user",)


def test_a_repeated_question_does_not_move_the_link(memory_db, raise_inquiry):
    first = rag.chat_turn("Do you have a loyalty program?")
    rag.chat_turn("Loyalty program?", first.session_id, first.visitor_id)

    assert [m for _, m, _ in _only_inquiry(memory_db)] == [first.user_message_id]


def test_a_turn_without_an_inquiry_links_nothing(memory_db, monkeypatch):
    monkeypatch.setattr(rag, "respond", lambda q, history=None: rag.AnswerResult("Yes."))
    rag.chat_turn("Is the K1 in stock?")

    assert _only_inquiry(memory_db) == []


def test_detail_uses_the_link_and_says_link(memory_db, raise_inquiry):
    # earlier customer messages come first, so the time guess would pick another one
    first = rag.chat_turn("hello")  # raises an inquiry too, on "loyalty program"
    memory_db.execute("DELETE FROM admin_inquiries")
    memory_db.execute("DELETE FROM unanswered_questions")
    turn = rag.chat_turn("Do you have a loyalty program?", first.session_id, first.visitor_id)
    ledger = memory_db.execute("SELECT id FROM unanswered_questions").fetchone()[0]

    [entry] = question_detail(ledger)["inquiries"]

    assert entry["trigger_method"] == "link"
    assert [m["id"] for m in entry["messages"] if m["triggered_inquiry"]] == [turn.user_message_id]
    assert all("reply_kind" in m and "by_admin" in m for m in entry["messages"])
    kinds = {m["role"]: m["reply_kind"] for m in entry["messages"]}
    assert kinds["user"] is None and kinds["assistant"] == "inquiry"


def test_an_inquiry_without_a_link_still_uses_time(memory_db):
    cid = _conversation(memory_db, ("user", "Do you have a loyalty program?"),
                        ("assistant", "We will check."))
    ledger = _ledger(memory_db)
    _inquiry(memory_db, ledger, cid)

    [entry] = question_detail(ledger)["inquiries"]

    assert entry["trigger_method"] == "time"
    assert [m["text"] for m in entry["messages"] if m["triggered_inquiry"]] == [
        "Do you have a loyalty program?"]


def test_a_deleted_message_falls_back_to_time_and_clears_the_link(memory_db, raise_inquiry):
    turn = rag.chat_turn("Do you have a loyalty program?")
    memory_db.execute("DELETE FROM messages WHERE id = %s", (turn.user_message_id,))
    ledger = memory_db.execute("SELECT id FROM unanswered_questions").fetchone()[0]

    assert _only_inquiry(memory_db)[0][1] is None  # ON DELETE SET NULL
    [entry] = question_detail(ledger)["inquiries"]
    assert entry["trigger_method"] == "time"


def test_a_repeat_question_leaves_an_older_unlinked_inquiry_alone(memory_db, raise_inquiry):
    cid = memory_db.execute("INSERT INTO conversations DEFAULT VALUES RETURNING id").fetchone()[0]
    session = memory_db.execute("SELECT session_id FROM conversations WHERE id = %s", (cid,)).fetchone()[0]
    ledger = memory_db.execute(
        "INSERT INTO unanswered_questions (question, normalized_question) "
        "VALUES ('loyalty program', 'loyalty program') RETURNING id").fetchone()[0]
    old = _inquiry(memory_db, ledger, cid)  # pre-0012 style: message_id NULL

    turn = rag.chat_turn("Do you have a loyalty program?", session)

    assert turn.reply_kind == "inquiry"
    assert memory_db.execute("SELECT id, message_id FROM admin_inquiries").fetchall() == [(old, None)]
    [entry] = question_detail(ledger)["inquiries"]
    assert entry["trigger_method"] == "time"
