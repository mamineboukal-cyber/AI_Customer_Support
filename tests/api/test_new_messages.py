"""GET /chat/{session_id}/messages, and the handoff and error replies taken from the
settings. Throwaway test DB (conftest.py); the model is scripted: no Gemini call."""
import uuid
from contextlib import contextmanager
from types import SimpleNamespace

import psycopg
import pytest
from fastapi.testclient import TestClient

import app.agent.respond as rag
from app.agent import graph as graph_module
from app.agent import guards, llm, prompts, results, tools
from app.agent.admin_reply import answer_inquiry
from app.api.chat import MESSAGES_PER_CALL
from app.main import app
from app.services import settings
from app.services.settings import SETTINGS
from tests.services.test_settings import reset

client = TestClient(app)
HANDOFF_TEXT = SETTINGS["handoff_notice"].default
ERROR_TEXT = SETTINGS["error_message"].default
OLD_HANDOFF = "I don't know. Let me connect you to a human agent."


@pytest.fixture
def sdb(memory_db):
    reset(memory_db)
    yield memory_db
    reset(memory_db)


def new_visitor(db):
    return db.execute("INSERT INTO visitors DEFAULT VALUES RETURNING id").fetchone()[0]


def new_conversation(db, visitor, turns=()):
    """turns: (role, text) pairs; assistant messages get reply_kind 'normal' unless a
    third item gives it. Returns (conversation id, session id, [message ids])."""
    cid, session = db.execute(
        "INSERT INTO conversations (visitor_id) VALUES (%s) RETURNING id, session_id", (visitor,)
    ).fetchone()
    ids = [add(db, cid, *turn) for turn in turns]
    return cid, session, ids


def add(db, cid, role, text, kind=None):
    if role == "assistant" and kind is None:
        kind = "normal"
    return db.execute(
        "INSERT INTO messages (conversation_id, role, content, reply_kind) "
        "VALUES (%s, %s, %s, %s) RETURNING id",
        (cid, role, text, kind),
    ).fetchone()[0]


def get(session, visitor, after=None):
    params = {} if visitor is None else {"visitor_id": str(visitor)}
    if after is not None:
        params["after"] = after
    return client.get(f"/chat/{session}/messages", params=params)


def snapshot(db):
    return [db.execute(f"SELECT * FROM {t} ORDER BY 1").fetchall()
            for t in ("visitors", "conversations", "messages")]


NOT_FOUND = {"detail": "conversation not found"}


# ----------------------------------------------------------- GET /chat/{id}/messages

@pytest.fixture
def chat_data(sdb):
    v = new_visitor(sdb)
    cid, session, ids = new_conversation(sdb, v, [
        ("user", "Is the K1 in stock?"), ("assistant", "Yes, 8 in stock."),
        ("user", "Loyalty program?"), ("assistant", "We will check.", "inquiry"),
        ("system", "internal note"),
    ])
    return SimpleNamespace(db=sdb, visitor=v, cid=cid, session=session, ids=ids)


def test_all_messages_oldest_first_without_system_messages(chat_data):
    t = chat_data

    response = get(t.session, t.visitor)

    assert response.status_code == 200
    body = response.json()
    assert [(m["id"], m["role"], m["text"], m["reply_kind"]) for m in body["messages"]] == [
        (t.ids[0], "user", "Is the K1 in stock?", None),
        (t.ids[1], "assistant", "Yes, 8 in stock.", "normal"),
        (t.ids[2], "user", "Loyalty program?", None),
        (t.ids[3], "assistant", "We will check.", "inquiry"),
    ]
    assert all(m["created_at"] for m in body["messages"])
    assert (body["has_more"], body["next_after"]) == (False, t.ids[3])


def test_after_returns_only_newer_messages(chat_data):
    t = chat_data

    body = get(t.session, t.visitor, after=t.ids[1]).json()

    assert [m["id"] for m in body["messages"]] == [t.ids[2], t.ids[3]]
    assert get(t.session, t.visitor, after=0).json()["messages"][0]["id"] == t.ids[0]


def test_after_the_last_message_is_empty_and_keeps_the_cursor(chat_data):
    t = chat_data

    body = get(t.session, t.visitor, after=t.ids[3]).json()

    assert body == {"messages": [], "has_more": False, "next_after": t.ids[3], "mode": "bot"}
    assert get(t.session, t.visitor, after="9" * 30).json()["messages"] == []


def test_another_conversations_messages_never_leak(chat_data):
    t = chat_data
    _, _, others = new_conversation(t.db, t.visitor, [("user", "other chat")])

    body = get(t.session, t.visitor).json()

    assert others[0] not in [m["id"] for m in body["messages"]]


def test_the_cap_and_has_more(sdb):
    v = new_visitor(sdb)
    cid, session, _ = new_conversation(sdb, v)
    ids = [add(sdb, cid, "user", f"m{i}") for i in range(MESSAGES_PER_CALL + 5)]

    first = get(session, v).json()
    second = get(session, v, after=first["next_after"]).json()

    assert MESSAGES_PER_CALL == 100
    assert [m["id"] for m in first["messages"]] == ids[:100]
    assert (first["has_more"], first["next_after"]) == (True, ids[99])
    assert [m["id"] for m in second["messages"]] == ids[100:]
    assert second["has_more"] is False


def test_exactly_the_cap_is_not_more(sdb):
    v = new_visitor(sdb)
    cid, session, _ = new_conversation(sdb, v)
    for i in range(MESSAGES_PER_CALL):
        add(sdb, cid, "user", f"m{i}")

    body = get(session, v).json()

    assert (len(body["messages"]), body["has_more"]) == (100, False)


def test_wrong_visitor_is_the_same_404(chat_data):
    t = chat_data
    stranger = new_visitor(t.db)

    for visitor in (stranger, uuid.uuid4(), None):
        response = get(t.session, visitor)
        assert response.status_code == 404
        assert response.json() == NOT_FOUND


def test_unknown_session_is_the_same_404(chat_data):
    response = get(uuid.uuid4(), chat_data.visitor)

    assert (response.status_code, response.json()) == (404, NOT_FOUND)


def test_a_conversation_without_visitor_is_never_shown(sdb):
    _, session, _ = new_conversation(sdb, None, [("user", "old conversation")])

    for visitor in (new_visitor(sdb), None):
        response = get(session, visitor)
        assert (response.status_code, response.json()) == (404, NOT_FOUND)


@pytest.mark.parametrize("bad", [
    "abc", "123", "", "null", str(uuid.UUID(int=1)).replace("-", ""),
    "{" + str(uuid.UUID(int=1)) + "}", "x" * 36,
])
def test_malformed_ids_are_the_same_404(chat_data, bad):
    t = chat_data

    as_visitor = client.get(f"/chat/{t.session}/messages", params={"visitor_id": bad})
    as_session = client.get(f"/chat/{bad or 'x'}/messages", params={"visitor_id": str(t.visitor)})

    assert (as_visitor.status_code, as_visitor.json()) == (404, NOT_FOUND)
    assert (as_session.status_code, as_session.json()) == (404, NOT_FOUND)


@pytest.mark.parametrize("after", ["-1", "abc", "1.5", "", "１"])
def test_a_malformed_after_is_a_detail_error(chat_data, after):
    response = get(chat_data.session, chat_data.visitor, after=after)

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)


def test_reading_never_writes(chat_data):
    t = chat_data
    before = snapshot(t.db)

    get(t.session, t.visitor)
    get(t.session, new_visitor(t.db))  # (the visitor is created by the test itself)
    after_one = snapshot(t.db)
    get(uuid.uuid4(), uuid.uuid4())
    get(t.session, None)
    get("abc", "abc")

    assert snapshot(t.db) == after_one
    assert after_one[1:] == before[1:]  # no conversation, no message


def test_the_connection_is_read_only(chat_data, monkeypatch):
    from app.services import conversations

    seen = []
    real = conversations.connect

    @contextmanager
    def spy():
        with real() as conn:
            yield conn
            # read while the connection is still ours: the pool resets it afterwards
            seen.append(conn.read_only)

    monkeypatch.setattr(conversations, "connect", spy)
    get(chat_data.session, chat_data.visitor)

    assert seen == [True]


def test_an_admin_answer_appears_through_the_endpoint(chat_data, monkeypatch):
    t = chat_data
    ledger = t.db.execute(
        "INSERT INTO unanswered_questions (question, normalized_question) "
        "VALUES ('loyalty program', 'loyalty program') RETURNING id").fetchone()[0]
    t.db.execute("INSERT INTO admin_inquiries (unanswered_question_id, conversation_id) "
                 "VALUES (%s, %s)", (ledger, t.cid))
    seen = get(t.session, t.visitor).json()["next_after"]
    monkeypatch.setattr(llm, "_generate", lambda contents, config=None: SimpleNamespace(
        text='{"covered": true, "reply": "Yes! 10% off after your third order."}',
        function_calls=None))

    [result] = answer_inquiry(ledger, "Yes, 10% off after the third order")
    body = get(t.session, t.visitor, after=seen).json()

    assert result.status == "delivered"
    assert [(m["role"], m["text"]) for m in body["messages"]] == [
        ("assistant", "Yes! 10% off after your third order.")]


# ------------------------------------------- handoff and error texts from the settings

@pytest.fixture
def model(monkeypatch):
    """model(output): every model call returns it (a str, a tool call name, or an
    Exception to raise)."""
    def script(output):
        def generate(contents, config=None):
            if isinstance(output, Exception):
                raise output
            if output == "transfer_to_human":
                return SimpleNamespace(function_calls=[SimpleNamespace(name=output, args={})],
                                       text=None)
            return SimpleNamespace(function_calls=None, text=output)

        monkeypatch.setattr(llm, "_generate", generate)

    return script


def edit(key, value):
    assert client.patch("/admin/settings", json={key: value}).status_code == 200


def test_handoff_uses_the_edited_notice(sdb, model):
    edit("handoff_notice", "I can't help with that one. Try another question.")
    model("transfer_to_human")

    body = client.post("/chat", json={"message": "i love you"}).json()

    assert body["reply"] == "I can't help with that one. Try another question."
    assert (body["reply_kind"], body["handoff"], body["inquiry"]) == ("handoff", True, False)
    stored = sdb.execute("SELECT content, reply_kind FROM messages WHERE role = 'assistant'").fetchall()
    assert stored == [("I can't help with that one. Try another question.", "handoff")]


def test_error_uses_the_edited_message(sdb, model):
    edit("error_message", "Oops, our side failed. Please retry.")
    model(RuntimeError("network down"))

    body = client.post("/chat", json={"message": "Is the K1 in stock?"}).json()

    assert body["reply"] == "Oops, our side failed. Please retry."
    assert (body["reply_kind"], body["handoff"]) == ("error", False)


def test_the_text_is_read_on_each_use(sdb, model):
    model("transfer_to_human")
    first = rag.respond("i love you")
    edit("handoff_notice", "Second notice.")
    second = rag.respond("i love you")

    assert (first.reply, first.kind) == (HANDOFF_TEXT, "handoff")
    assert (second.reply, second.kind) == ("Second notice.", "handoff")


def test_an_ignored_inquiry_and_a_failed_recording_use_the_settings_too(sdb, model, monkeypatch):
    edit("handoff_notice", "Edited handoff.")
    edit("error_message", "Edited error.")
    sdb.execute("INSERT INTO unanswered_questions (question, normalized_question, status) "
                "VALUES ('loyalty program', 'loyalty program', 'ignored')")
    monkeypatch.setattr(rag, "respond", lambda q, history=None: rag.AnswerResult(
        "We will check and come back to you.", "loyalty program"))

    ignored = rag.chat_turn("Loyalty program?")
    monkeypatch.setattr(rag, "record_inquiry", lambda *a: (_ for _ in ()).throw(RuntimeError("down")))
    failed = rag.chat_turn("Loyalty program?")

    assert (ignored.reply, ignored.reply_kind) == ("Edited handoff.", "handoff")
    assert (failed.reply, failed.reply_kind) == ("Edited error.", "error")


def test_without_a_readable_settings_table_the_defaults_are_used(model, monkeypatch):
    def broken():
        raise psycopg.OperationalError("relation settings does not exist")

    monkeypatch.setattr(settings, "connect", broken)

    model("transfer_to_human")
    handoff = rag.respond("i love you")
    model(RuntimeError("network down"))
    error = rag.respond("Is the K1 in stock?")

    assert (handoff.reply, handoff.kind) == (HANDOFF_TEXT, "handoff")
    assert (error.reply, error.kind) == (ERROR_TEXT, "error")


def test_the_new_defaults_promise_no_human():
    for text in (HANDOFF_TEXT, ERROR_TEXT):
        assert "human" not in text.lower() and "agent" not in text.lower()


def test_the_old_wording_is_gone_from_the_instructions_and_tools():
    words = prompts.SYSTEM_PROMPT + " ".join(
        d.description for d in tools.TOOLS[0].function_declarations)
    assert "human agent" not in words
    for module in (rag, graph_module, guards, llm, prompts, results, tools):
        assert not hasattr(module, "HANDOFF_MESSAGE") and not hasattr(module, "ERROR_MESSAGE")


# --------------------------------------------------- the flag does not depend on text

@pytest.mark.parametrize("text", [HANDOFF_TEXT, ERROR_TEXT, OLD_HANDOFF])
def test_a_normal_reply_with_a_handoff_or_error_text_is_still_normal(sdb, model, text):
    # the model writes exactly the notice text as an ordinary answer: still "normal"
    model(text)

    body = client.post("/chat", json={"message": "hello"}).json()

    assert body["reply"] == text
    assert (body["reply_kind"], body["handoff"]) == ("normal", False)


def test_a_handoff_whose_text_equals_a_normal_reply_is_still_a_handoff(sdb, model):
    edit("handoff_notice", "Yes, 8 in stock.")
    model("transfer_to_human")

    body = client.post("/chat", json={"message": "i love you"}).json()

    assert (body["reply"], body["reply_kind"], body["handoff"]) == (
        "Yes, 8 in stock.", "handoff", True)


def test_old_stored_messages_keep_their_old_text(sdb, model):
    v = new_visitor(sdb)
    _, session, _ = new_conversation(sdb, v, [
        ("user", "i love you"), ("assistant", OLD_HANDOFF, "handoff")])
    edit("handoff_notice", "Something new.")

    body = get(session, v).json()

    assert body["messages"][1]["text"] == OLD_HANDOFF


# ------------------------------------------ /chat returns the ids of the stored messages

def test_chat_returns_the_ids_of_the_two_stored_messages(sdb, model):
    model("Yes, 8 in stock.")

    body = client.post("/chat", json={"message": "Is the K1 in stock?"}).json()

    # the old fields are unchanged; the ids are new fields
    assert {"reply", "session_id", "visitor_id", "reply_kind", "handoff", "inquiry"} <= set(body)
    stored = sdb.execute("SELECT id, role FROM messages ORDER BY id").fetchall()
    assert stored == [(body["user_message_id"], "user"), (body["reply_message_id"], "assistant")]


def test_polling_after_the_reply_id_shows_only_what_came_later(sdb, model):
    model("We will check.")
    body = client.post("/chat", json={"message": "Loyalty program?"}).json()
    cid = sdb.execute("SELECT conversation_id FROM messages WHERE id = %s",
                      (body["reply_message_id"],)).fetchone()[0]

    assert get(body["session_id"], body["visitor_id"], after=body["reply_message_id"]).json()[
        "messages"] == []
    later = add(sdb, cid, "assistant", "Yes, 10% off after your third order.")
    polled = get(body["session_id"], body["visitor_id"], after=body["reply_message_id"]).json()

    assert [(m["id"], m["text"]) for m in polled["messages"]] == [
        (later, "Yes, 10% off after your third order.")]


def test_save_message_returns_the_new_id(sdb):
    from app.services.conversations import save_message

    cid, _, _ = new_conversation(sdb, new_visitor(sdb))
    first = save_message(cid, "user", "a")
    second = save_message(cid, "assistant", "b", "normal")

    assert second > first
    assert sdb.execute("SELECT id FROM messages WHERE conversation_id = %s ORDER BY id",
                       (cid,)).fetchall() == [(first,), (second,)]
