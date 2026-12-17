"""Conversation mode (bot / waiting_human / human): the handoff puts a conversation in
waiting_human, the bot is silent outside bot mode, and it resumes after the team has
been inactive long enough. Throwaway test DB (conftest.py); the model is replaced, and
in silent turns any model call fails the test."""
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient

import app.agent.respond as rag
from app.agent import llm
from app.main import app
from app.services import handoff
from app.services.handoff import HUMAN_SILENCE_RESUME, WAITING_HUMAN_RESUME
from app.services.settings import SETTINGS

client = TestClient(app)

T = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
NOTICE = SETTINGS["waiting_human_notice"].default
DURATIONS = [("waiting_human", WAITING_HUMAN_RESUME), ("human", HUMAN_SILENCE_RESUME)]


@pytest.fixture
def mdb(memory_db):
    """memory_db with the ui texts at their defaults."""
    for key in ("waiting_human_notice", "handoff_notice", "error_message"):
        memory_db.execute("UPDATE settings SET value = %s WHERE key = %s",
                          (SETTINGS[key].default, key))
    return memory_db


@pytest.fixture
def model(monkeypatch):
    """model(result) makes respond() return `result`; .calls counts the calls. Gemini
    itself is never reachable."""
    def no_gemini(*a, **k):
        raise AssertionError("Gemini must not be called")

    monkeypatch.setattr(llm, "_generate", no_gemini)
    state = {"result": rag.AnswerResult("Yes, the K1 is in stock."), "calls": 0}

    def respond(question, history=None):
        state["calls"] += 1
        result = state["result"]
        return result() if callable(result) else result

    monkeypatch.setattr(rag, "respond", respond)

    class Model:
        def __call__(self, result):
            state["result"] = result

        @property
        def calls(self):
            return state["calls"]

    return Model()


def conversation(db, session):
    return db.execute(
        "SELECT mode, mode_updated_at FROM conversations WHERE session_id = %s", (session,)
    ).fetchone()


def set_mode(db, session, mode, at):
    db.execute("UPDATE conversations SET mode = %s, mode_updated_at = %s WHERE session_id = %s",
               (mode, at, session))


def messages(db, session):
    return db.execute(
        "SELECT m.role, m.content, m.reply_kind FROM messages m "
        "JOIN conversations c ON c.id = m.conversation_id WHERE c.session_id = %s ORDER BY m.id",
        (session,),
    ).fetchall()


def started(db, model, mode, at):
    """A conversation with one answered turn, then put in `mode` since `at`."""
    first = rag.chat_turn("hello", now=(at or T) - timedelta(minutes=1))
    set_mode(db, first.session_id, mode, at)
    return first


# ---------------------------------------------------------------- bot mode

def test_a_new_session_is_in_bot_mode(mdb, model):
    turn = rag.chat_turn("Is the K1 in stock?")

    assert (turn.mode, turn.bot_silent) == ("bot", False)
    assert conversation(mdb, turn.session_id) == ("bot", None)


def test_an_old_conversation_without_a_mode_is_answered_as_bot(mdb, model):
    # inserted without naming the column, as every conversation before 0013
    session = mdb.execute(
        "INSERT INTO conversations DEFAULT VALUES RETURNING session_id").fetchone()[0]

    turn = rag.chat_turn("Is the K1 in stock?", session)

    assert model.calls == 1
    assert (turn.reply, turn.reply_kind, turn.mode) == ("Yes, the K1 is in stock.", "normal", "bot")


def test_a_handoff_puts_the_conversation_in_waiting_human(mdb, model):
    model(rag.handoff_result)

    turn = rag.chat_turn("I am angry", now=T)

    assert (turn.reply_kind, turn.mode, turn.bot_silent) == ("handoff", "waiting_human", False)
    assert turn.reply == SETTINGS["handoff_notice"].default
    assert conversation(mdb, turn.session_id) == ("waiting_human", T)
    # the handoff reply itself is stored, as before
    assert [k for _, _, k in messages(mdb, turn.session_id)] == [None, "handoff"]


def test_without_a_clock_the_handoff_time_is_the_database_now(mdb, model):
    model(rag.handoff_result)
    before = mdb.execute("SELECT now()").fetchone()[0]

    turn = rag.chat_turn("I am angry")

    mode, at = conversation(mdb, turn.session_id)
    after = mdb.execute("SELECT now()").fetchone()[0]
    assert mode == "waiting_human" and before <= at <= after


def test_an_ignored_inquiry_is_a_handoff_and_goes_to_waiting_human(mdb, model, monkeypatch):
    model(rag.AnswerResult("We will check.", "loyalty program"))
    monkeypatch.setattr(rag, "record_inquiry", lambda conversation_id, topic: False)

    turn = rag.chat_turn("Loyalty program?", now=T)

    assert (turn.reply_kind, turn.mode) == ("handoff", "waiting_human")
    assert conversation(mdb, turn.session_id) == ("waiting_human", T)


@pytest.mark.parametrize("result, kind", [
    (rag.AnswerResult("Yes."), "normal"),
    (rag.AnswerResult("We will check and come back to you.", "loyalty program"), "inquiry"),
    (rag.error_result, "error"),
])
def test_normal_replies_errors_and_inquiries_keep_bot_mode(mdb, model, result, kind):
    model(result)

    turn = rag.chat_turn("Loyalty program?", now=T)

    assert (turn.reply_kind, turn.mode, turn.bot_silent) == (kind, "bot", False)
    assert conversation(mdb, turn.session_id) == ("bot", None)


def test_a_failed_inquiry_recording_is_an_error_and_keeps_bot_mode(mdb, model, monkeypatch):
    model(rag.AnswerResult("We will check.", "loyalty program"))

    def broken(conversation_id, topic):
        raise RuntimeError("database down")

    monkeypatch.setattr(rag, "record_inquiry", broken)

    turn = rag.chat_turn("Loyalty program?", now=T)

    assert (turn.reply_kind, turn.mode) == ("error", "bot")
    assert conversation(mdb, turn.session_id) == ("bot", None)


def test_the_inquiry_still_links_to_its_message_in_bot_mode(mdb, model):
    model(rag.AnswerResult("We will check and come back to you.", "loyalty program"))

    turn = rag.chat_turn("Loyalty program?", now=T)

    assert mdb.execute("SELECT message_id FROM admin_inquiries").fetchall() == [
        (turn.user_message_id,)]


def test_the_messages_of_a_turn_get_the_fake_time(mdb, model):
    turn = rag.chat_turn("Is the K1 in stock?", now=T)

    assert mdb.execute(
        "SELECT created_at FROM messages WHERE id IN (%s, %s)",
        (turn.user_message_id, turn.reply_message_id),
    ).fetchall() == [(T,), (T,)]


def test_the_old_two_value_chat_api_still_works(mdb, model):
    reply, session = rag.chat("Is the K1 in stock?")
    assert reply == "Yes, the K1 is in stock."
    assert rag.chat("And the X1?", session)[1] == session


def test_a_chat_turn_built_the_old_way_has_the_bot_defaults():
    turn = rag.ChatTurn("hi", "normal", "s", "v", 1, 2)
    assert (turn.mode, turn.bot_silent) == ("bot", False)


# ---------------------------------------------------------------- the silent bot

@pytest.mark.parametrize("mode, duration", DURATIONS)
def test_the_bot_is_silent_and_the_model_is_not_called(mdb, model, mode, duration):
    first = started(mdb, model, mode, T)
    calls = model.calls

    turn = rag.chat_turn("Anyone there?", first.session_id, first.visitor_id,
                         now=T + timedelta(minutes=5))

    assert model.calls == calls  # no model call
    assert (turn.reply, turn.reply_kind, turn.mode, turn.bot_silent) == (
        NOTICE, "handoff", mode, True)
    assert turn.reply_message_id is None
    assert messages(mdb, first.session_id)[-1] == ("user", "Anyone there?", None)
    assert mdb.execute("SELECT created_at FROM messages WHERE id = %s",
                       (turn.user_message_id,)).fetchone() == (T + timedelta(minutes=5),)
    # a customer message is not team activity: the clock is not reset
    assert conversation(mdb, first.session_id) == (mode, T)


@pytest.mark.parametrize("mode, duration", DURATIONS)
def test_a_silent_turn_raises_no_inquiry(mdb, model, mode, duration):
    first = started(mdb, model, mode, T)
    model(rag.AnswerResult("We will check.", "loyalty program"))

    rag.chat_turn("Loyalty program?", first.session_id, first.visitor_id, now=T)

    assert mdb.execute("SELECT count(*) FROM admin_inquiries").fetchone() == (0,)


def test_the_silent_reply_is_the_edited_notice(mdb, model):
    mdb.execute("UPDATE settings SET value = 'Hold on' WHERE key = 'waiting_human_notice'")
    first = started(mdb, model, "human", T)

    turn = rag.chat_turn("hi", first.session_id, first.visitor_id, now=T)

    assert turn.reply == "Hold on"


# ---------------------------------------------------------------- auto-resume

@pytest.mark.parametrize("mode, duration", DURATIONS)
@pytest.mark.parametrize("elapsed", [timedelta(seconds=-1), timedelta(0)])
def test_up_to_the_duration_the_bot_stays_silent(mdb, model, mode, duration, elapsed):
    first = started(mdb, model, mode, T)
    calls = model.calls

    turn = rag.chat_turn("hi", first.session_id, first.visitor_id, now=T + duration + elapsed)

    assert (turn.bot_silent, turn.mode, model.calls) == (True, mode, calls)
    assert conversation(mdb, first.session_id) == (mode, T)


@pytest.mark.parametrize("mode, duration", DURATIONS)
def test_just_after_the_duration_the_bot_resumes_and_answers(mdb, model, mode, duration):
    first = started(mdb, model, mode, T)
    calls = model.calls

    turn = rag.chat_turn("Is the K1 in stock?", first.session_id, first.visitor_id,
                         now=T + duration + timedelta(microseconds=1))

    assert model.calls == calls + 1
    assert (turn.reply, turn.reply_kind, turn.mode, turn.bot_silent) == (
        "Yes, the K1 is in stock.", "normal", "bot", False)
    assert turn.reply_message_id is not None
    # mode_updated_at keeps the time of the team's last activity
    assert conversation(mdb, first.session_id) == ("bot", T)
    assert messages(mdb, first.session_id)[-2:] == [
        ("user", "Is the K1 in stock?", None), ("assistant", "Yes, the K1 is in stock.", "normal")]


def test_the_durations():
    assert WAITING_HUMAN_RESUME == timedelta(hours=2)
    assert HUMAN_SILENCE_RESUME == timedelta(minutes=30)


@pytest.mark.parametrize("mode", ["waiting_human", "human"])
def test_without_a_mode_time_the_next_message_resumes_the_bot(mdb, model, mode):
    first = started(mdb, model, mode, None)

    turn = rag.chat_turn("Is the K1 in stock?", first.session_id, first.visitor_id, now=T)

    assert (turn.mode, turn.bot_silent, turn.reply_kind) == ("bot", False, "normal")
    assert conversation(mdb, first.session_id) == ("bot", None)


def test_after_resuming_a_new_handoff_waits_again_from_its_own_time(mdb, model):
    first = started(mdb, model, "waiting_human", T)
    later = T + WAITING_HUMAN_RESUME + timedelta(minutes=1)
    model(rag.handoff_result)

    turn = rag.chat_turn("still angry", first.session_id, first.visitor_id, now=later)

    assert (turn.reply_kind, turn.mode, turn.bot_silent) == ("handoff", "waiting_human", False)
    assert conversation(mdb, first.session_id) == ("waiting_human", later)


def test_the_resume_rule():
    at = T + HUMAN_SILENCE_RESUME
    assert handoff.bot_resumes("bot", None, T) is False
    assert handoff.bot_resumes("human", T, at) is False
    assert handoff.bot_resumes("human", T, at + timedelta(microseconds=1)) is True
    assert handoff.bot_resumes("waiting_human", None, T) is True


# ---------------------------------------------------------------- concurrency

def test_a_team_member_taking_over_during_the_model_call_keeps_human(mdb, model):
    """The admin writes while the bot is still answering: the customer's message and the
    bot's reply are stored, and a handoff does not demote 'human' to 'waiting_human'."""
    first = rag.chat_turn("hello", now=T)

    def admin_takes_over():
        set_mode(mdb, first.session_id, "human", T)
        return rag.handoff_result()

    model(admin_takes_over)
    turn = rag.chat_turn("I am angry", first.session_id, first.visitor_id, now=T)

    assert (turn.reply_kind, turn.mode, turn.bot_silent) == ("handoff", "human", False)
    assert conversation(mdb, first.session_id) == ("human", T)
    assert messages(mdb, first.session_id)[-1][2] == "handoff"


def test_the_mode_check_locks_the_conversation_row(mdb, model, db2):
    first = rag.chat_turn("hello")
    cid = mdb.execute("SELECT id FROM conversations").fetchone()[0]
    db2.execute("SET lock_timeout = '200ms'")

    from app.core.db import connect
    with connect() as conn:
        handoff.lock_mode(conn, cid)
        with pytest.raises(psycopg.errors.LockNotAvailable):
            db2.execute("UPDATE conversations SET mode = 'human' WHERE id = %s", (cid,))
    db2.execute("UPDATE conversations SET mode = 'human' WHERE id = %s", (cid,))  # released
    assert conversation(mdb, first.session_id)[0] == "human"


# ---------------------------------------------------------------- HTTP

OLD_CHAT_FIELDS = {"reply", "session_id", "visitor_id", "reply_kind", "handoff", "inquiry",
                   "user_message_id", "reply_message_id"}


def test_post_chat_in_bot_mode_keeps_its_fields_and_adds_mode(mdb, model):
    body = client.post("/chat", json={"message": "Is the K1 in stock?"}).json()

    assert set(body) == OLD_CHAT_FIELDS | {"mode", "bot_silent"}
    assert (body["reply"], body["reply_kind"], body["handoff"], body["inquiry"]) == (
        "Yes, the K1 is in stock.", "normal", False, False)
    assert isinstance(body["reply_message_id"], int)
    assert (body["mode"], body["bot_silent"]) == ("bot", False)


def test_post_chat_after_a_handoff_says_waiting_human(mdb, model):
    model(rag.handoff_result)
    body = client.post("/chat", json={"message": "I am angry"}).json()

    assert (body["reply_kind"], body["handoff"], body["mode"], body["bot_silent"]) == (
        "handoff", True, "waiting_human", False)


@pytest.mark.parametrize("mode", ["waiting_human", "human"])
def test_post_chat_while_silent(mdb, model, mode):
    first = client.post("/chat", json={"message": "hello"}).json()
    now = mdb.execute("SELECT now()").fetchone()[0]
    set_mode(mdb, first["session_id"], mode, now)

    body = client.post("/chat", json={"message": "hi?", "session_id": first["session_id"],
                                      "visitor_id": first["visitor_id"]}).json()

    assert set(body) == OLD_CHAT_FIELDS | {"mode", "bot_silent"}
    assert body == {
        "reply": NOTICE, "session_id": first["session_id"], "visitor_id": first["visitor_id"],
        "reply_kind": "handoff", "handoff": True, "inquiry": False,
        "user_message_id": body["user_message_id"], "reply_message_id": None,
        "mode": mode, "bot_silent": True,
    }
    assert isinstance(body["user_message_id"], int)


def _get(first):
    return client.get(f"/chat/{first['session_id']}/messages",
                      params={"visitor_id": first["visitor_id"]})


def test_get_messages_keeps_its_fields_and_adds_mode(mdb, model):
    first = client.post("/chat", json={"message": "hello"}).json()

    body = _get(first).json()

    assert set(body) == {"messages", "has_more", "next_after", "mode"}
    assert body["mode"] == "bot"
    assert set(body["messages"][0]) == {"id", "role", "text", "created_at", "reply_kind", "by_admin",
                                        "rating"}


@pytest.mark.parametrize("mode, duration", DURATIONS)
def test_get_messages_shows_the_mode_until_it_has_run_out(mdb, model, mode, duration):
    first = client.post("/chat", json={"message": "hello"}).json()
    now = mdb.execute("SELECT now()").fetchone()[0]

    set_mode(mdb, first["session_id"], mode, now - duration + timedelta(minutes=1))
    assert _get(first).json()["mode"] == mode

    # run out: the customer's next message would be answered by the bot
    set_mode(mdb, first["session_id"], mode, now - duration - timedelta(minutes=1))
    assert _get(first).json()["mode"] == "bot"
    # reading never changes the stored mode
    assert conversation(mdb, first["session_id"])[0] == mode


def test_get_messages_of_an_unknown_session_is_still_404(mdb):
    response = client.get("/chat/00000000-0000-0000-0000-000000000000/messages",
                          params={"visitor_id": "00000000-0000-0000-0000-000000000000"})
    assert response.status_code == 404
    assert response.json() == {"detail": "conversation not found"}
