"""Admin routes of the human handoff: list conversations by mode, the team's message,
return-to-bot, and `mode` in the visitor and detail views. Throwaway test DB
(conftest.py); the model must never be called."""
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

import app.agent.respond as rag
from app.agent import llm
from app.main import app
from app.services.handoff import HUMAN_SILENCE_RESUME, WAITING_HUMAN_RESUME

client = TestClient(app)
EPS = timedelta(minutes=1)


@pytest.fixture(autouse=True)
def no_model(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("the model must not be called")

    monkeypatch.setattr(llm, "_generate", boom)
    monkeypatch.setattr(rag, "respond", boom)


def now():
    return datetime.now(UTC)


def conv(db, mode="bot", updated=None, texts=("hello",), start=None):
    start = start or now() - timedelta(days=1)
    cid = db.execute(
        "INSERT INTO conversations (started_at, mode, mode_updated_at) VALUES (%s, %s, %s) "
        "RETURNING id", (start, mode, updated)).fetchone()[0]
    for i, t in enumerate(texts):
        db.execute("INSERT INTO messages (conversation_id, role, content, created_at) "
                   "VALUES (%s, 'user', %s, %s)", (cid, t, start + i * EPS))
    return cid


def stored(db, cid):
    return db.execute("SELECT mode, mode_updated_at FROM conversations WHERE id = %s",
                      (cid,)).fetchone()


# ---------------------------------------------------------------- POST messages

def test_admin_message_is_stored_as_admin_and_sets_human(memory_db):
    cid = conv(memory_db, "waiting_human", now() - EPS)
    before = now()

    r = client.post(f"/admin/conversations/{cid}/messages", json={"text": "  On it.  "})

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == "human" and body["previous_mode"] == "waiting_human"
    assert body["message"]["text"] == "On it."
    assert body["message"]["role"] == "assistant"
    assert body["message"]["reply_kind"] == "normal" and body["message"]["by_admin"] is True
    row = memory_db.execute(
        "SELECT role, content, reply_kind, by_admin FROM messages WHERE id = %s",
        (body["message"]["id"],)).fetchone()
    assert row == ("assistant", "On it.", "normal", True)
    mode, at = stored(memory_db, cid)
    assert mode == "human"
    assert at >= before


def test_admin_message_is_visible_to_the_customer_with_by_admin(memory_db):
    vid = memory_db.execute("INSERT INTO visitors DEFAULT VALUES RETURNING id").fetchone()[0]
    cid, session = memory_db.execute(
        "INSERT INTO conversations (visitor_id) VALUES (%s) RETURNING id, session_id",
        (vid,)).fetchone()
    client.post(f"/admin/conversations/{cid}/messages", json={"text": "Hi from the team"})

    r = client.get(f"/chat/{session}/messages", params={"visitor_id": str(vid)})

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == "human"
    last = body["messages"][-1]
    assert last["text"] == "Hi from the team"
    assert last["by_admin"] is True and last["role"] == "assistant"


def test_previous_mode_is_the_effective_mode(memory_db):
    expired = conv(memory_db, "human", now() - HUMAN_SILENCE_RESUME - EPS)
    live = conv(memory_db, "human", now() - EPS)
    plain = conv(memory_db)

    prev = [client.post(f"/admin/conversations/{c}/messages", json={"text": "x"}).json()
            ["previous_mode"] for c in (expired, live, plain)]

    assert prev == ["bot", "human", "bot"]


@pytest.mark.parametrize("text", ["", "   \n ", "x" * 2001, " " + "x" * 2001])
def test_admin_message_refusals_400(memory_db, text):
    cid = conv(memory_db)
    r = client.post(f"/admin/conversations/{cid}/messages", json={"text": text})
    assert r.status_code == 400 and isinstance(r.json()["detail"], str)
    assert stored(memory_db, cid)[0] == "bot"
    assert memory_db.execute("SELECT count(*) FROM messages WHERE by_admin").fetchone()[0] == 0


def test_admin_message_at_the_limit_is_accepted(memory_db):
    cid = conv(memory_db)
    assert client.post(f"/admin/conversations/{cid}/messages",
                       json={"text": " " + "x" * 2000 + " "}).status_code == 200


@pytest.mark.parametrize("raw", ["999", "abc", "1.5", "-1", "0", "99999999999999999999"])
def test_admin_routes_unknown_or_malformed_id_404(memory_db, raw):
    for path, body in (("messages", {"text": "hi"}), ("return-to-bot", None)):
        r = client.post(f"/admin/conversations/{raw}/{path}", json=body)
        assert r.status_code == 404, (path, r.text)
        assert r.json() == client.get(f"/admin/conversations/{raw}").json()


# ---------------------------------------------------------------- return-to-bot

@pytest.mark.parametrize("mode,age,previous,changed", [
    ("waiting_human", EPS, "waiting_human", True),
    ("human", EPS, "human", True),
    ("human", HUMAN_SILENCE_RESUME + EPS, "bot", False),
    ("waiting_human", WAITING_HUMAN_RESUME + EPS, "bot", False),
    ("bot", None, "bot", False),
])
def test_return_to_bot(memory_db, mode, age, previous, changed):
    updated = now() - age if age else None
    cid = conv(memory_db, mode, updated)
    old = stored(memory_db, cid)[1]

    r = client.post(f"/admin/conversations/{cid}/return-to-bot")

    assert r.status_code == 200, r.text
    assert r.json() == {"conversation_id": cid, "previous_mode": previous, "mode": "bot",
                        "changed": changed}
    assert stored(memory_db, cid) == ("bot", old)


def test_return_to_bot_twice_reports_unchanged(memory_db):
    cid = conv(memory_db, "human", now())
    assert client.post(f"/admin/conversations/{cid}/return-to-bot").json()["changed"] is True
    assert client.post(f"/admin/conversations/{cid}/return-to-bot").json()["changed"] is False


# ---------------------------------------------------------------- list

@pytest.fixture
def mixed(memory_db):
    db, t = memory_db, now()
    ids = {
        "wait": conv(db, "waiting_human", t - EPS, ["wait q"], start=t - timedelta(hours=3)),
        "wait_dead": conv(db, "waiting_human", t - WAITING_HUMAN_RESUME - EPS, ["dead"],
                          start=t - timedelta(hours=5)),
        "wait_null": conv(db, "waiting_human", None, ["nullwait"], start=t - timedelta(hours=6)),
        "human": conv(db, "human", t - EPS, ["human q", "two"], start=t - timedelta(hours=1)),
        "human_dead": conv(db, "human", t - HUMAN_SILENCE_RESUME - EPS, ["hd"],
                           start=t - timedelta(hours=4)),
        "bot": conv(db, "bot", None, ["bot q"], start=t - timedelta(hours=2)),
    }
    return ids


def test_list_waiting_first_then_newest_activity_with_effective_modes(mixed):
    r = client.get("/admin/conversations")

    assert r.status_code == 200, r.text
    body = r.json()
    assert [c["id"] for c in body["conversations"]] == [
        mixed[k] for k in ("wait", "human", "bot", "human_dead", "wait_dead", "wait_null")]
    modes = {c["id"]: c["mode"] for c in body["conversations"]}
    assert modes[mixed["wait"]] == "waiting_human" and modes[mixed["human"]] == "human"
    for k in ("wait_dead", "wait_null", "human_dead", "bot"):
        assert modes[mixed[k]] == "bot"
    assert body["total"] == 6 and body["waiting_human"] == 1
    first = body["conversations"][1]
    assert set(first) == {"id", "visitor_id", "mode", "mode_updated_at", "messages",
                          "last_message_at", "preview", "unread", "last_customer_id"}
    assert first["messages"] == 2 and first["preview"] == "two"
    assert first["visitor_id"] is None and first["mode_updated_at"] is not None


def test_inbox_search_filters_before_paging_and_previews_last_message(memory_db, mixed):
    db = memory_db
    recent = conv(db, texts=["Price 50%_OFF", "last"], start=now())
    conv(db, texts=["Price 50xxOFF"])
    body = client.get("/admin/conversations", params={"q": " 50%_off ", "mode": "bot"}).json()
    assert body["total"] == 1 and body["waiting_human"] == 1
    assert [(c["id"], c["preview"]) for c in body["conversations"]] == [(recent, "last")]
    assert client.get("/admin/conversations", params={"q": "50%", "mode": "human"}).json()["total"] == 0
    assert client.get("/admin/conversations", params={"q": "x" * 201}).status_code == 422
    page = client.get("/admin/conversations?limit=1&offset=1&q=50").json()
    assert page["total"] == 2 and len(page["conversations"]) == 1
    assert client.get("/admin/conversations?offset=100").json() == {
        "total": 8, "waiting_human": 1, "conversations": [],
    }


def test_inbox_unread_after_customer_until_team_reply(memory_db):
    db = memory_db
    cid = conv(db)
    empty = conv(db, texts=[])
    db.execute("INSERT INTO messages (conversation_id, role, content, reply_kind) "
               "VALUES (%s, 'assistant', 'bot reply', 'normal')", (cid,))

    def row(key):
        rows = client.get("/admin/conversations").json()["conversations"]
        return next(item for item in rows if item["id"] == key)

    assert row(empty)["unread"] is False and row(empty)["preview"] is None
    initial = row(cid)
    assert initial["preview"] == "bot reply" and initial["unread"] is True
    assert client.post(f"/admin/conversations/{cid}/messages", json={"text": "Team answer"}).status_code == 200
    assert row(cid)["unread"] is False
    assert client.get("/admin/conversations?q=team").json()["total"] == 1
    db.execute("INSERT INTO messages (conversation_id, role, content) VALUES (%s, 'user', 'again')", (cid,))
    assert row(cid)["unread"] is True
    assert row(cid)["last_customer_id"] > initial["last_customer_id"]


def test_inbox_stable_ties_across_pages(memory_db):
    start = now()
    ids = [conv(memory_db, start=start) for _ in range(3)]
    pages = [client.get(f"/admin/conversations?limit=1&offset={i}").json() for i in range(3)]
    assert [page["conversations"][0]["id"] for page in pages] == ids[::-1]


def test_list_entry_keeps_the_stored_mode_updated_at_when_expired(mixed, memory_db):
    body = client.get("/admin/conversations?mode=bot").json()
    entry = next(c for c in body["conversations"] if c["id"] == mixed["wait_dead"])
    assert entry["mode"] == "bot" and entry["mode_updated_at"] is not None


@pytest.mark.parametrize("mode,keys,total", [
    ("waiting_human", ["wait"], 1),
    ("human", ["human"], 1),
    ("bot", ["bot", "human_dead", "wait_dead", "wait_null"], 4),
])
def test_list_filter_uses_the_effective_mode(mixed, mode, keys, total):
    body = client.get(f"/admin/conversations?mode={mode}").json()
    assert [c["id"] for c in body["conversations"]] == [mixed[k] for k in keys]
    assert body["total"] == total
    assert body["waiting_human"] == 1  # independent of the filter


def test_list_paging_and_validation(mixed):
    page = client.get("/admin/conversations?limit=2&offset=1").json()
    assert len(page["conversations"]) == 2 and page["total"] == 6
    for q in ("mode=nope", "limit=0", "limit=101", "offset=-1"):
        r = client.get(f"/admin/conversations?{q}")
        assert r.status_code == 422 and isinstance(r.json()["detail"], str), q


def test_mode_in_visitor_conversations_and_detail(memory_db):
    vid = memory_db.execute("INSERT INTO visitors DEFAULT VALUES RETURNING id").fetchone()[0]
    t = now()
    live = conv(memory_db, "human", t - EPS)
    dead = conv(memory_db, "waiting_human", t - WAITING_HUMAN_RESUME - EPS)
    memory_db.execute("UPDATE conversations SET visitor_id = %s WHERE id IN (%s, %s)",
                      (vid, live, dead))

    got = client.get(f"/admin/visitors/{vid}/conversations").json()["conversations"]

    assert {c["id"]: c["mode"] for c in got} == {live: "human", dead: "bot"}
    assert client.get(f"/admin/conversations/{live}").json()["mode"] == "human"
    assert client.get(f"/admin/conversations/{dead}").json()["mode"] == "bot"


# ---------------------------------------------------------------- mark an inquiry answered

def waiting_inquiry(db, cid, created_at):
    ledger_id = db.execute(
        "INSERT INTO unanswered_questions (question, normalized_question) "
        "VALUES ('x1 battery life', 'x1 battery life') RETURNING id").fetchone()[0]
    return ledger_id, db.execute(
        "INSERT INTO admin_inquiries (unanswered_question_id, conversation_id, created_at) "
        "VALUES (%s, %s, %s) RETURNING id", (ledger_id, cid, created_at)).fetchone()[0]


def team_message(db, cid, text, created_at):
    db.execute("INSERT INTO messages (conversation_id, role, content, reply_kind, by_admin, "
               "created_at) VALUES (%s, 'assistant', %s, 'normal', true, %s)",
               (cid, text, created_at))


def inquiry_row(db, inquiry_id):
    return db.execute("SELECT status, admin_answer, answered_at IS NOT NULL, "
                      "delivered_at IS NOT NULL FROM admin_inquiries WHERE id = %s",
                      (inquiry_id,)).fetchone()


def mark(cid, inquiry_id):
    return client.post(f"/admin/conversations/{cid}/inquiries/{inquiry_id}/mark-answered")


def test_mark_answered_records_the_teams_latest_reply(memory_db):
    t = now() - timedelta(hours=1)
    cid = conv(memory_db, "human", t, start=t - EPS)
    ledger_id, iid = waiting_inquiry(memory_db, cid, t)
    team_message(memory_db, cid, "About 20 hours.", t + EPS)
    team_message(memory_db, cid, "About 20 hours, sorry: 18.", t + 2 * EPS)

    r = mark(cid, iid)

    assert r.status_code == 200, r.text
    assert r.json() == {"inquiry_id": iid, "status": "delivered",
                        "admin_answer": "About 20 hours, sorry: 18."}
    assert inquiry_row(memory_db, iid) == ("delivered", "About 20 hours, sorry: 18.", True, True)
    # the question itself is unchanged: other customers may still wait on it
    assert memory_db.execute("SELECT status FROM unanswered_questions WHERE id = %s",
                             (ledger_id,)).fetchone() == ("pending",)
    detail = client.get(f"/admin/conversations/{cid}").json()
    assert [(i["inquiry_id"], i["status"]) for i in detail["inquiries"]] == [(iid, "delivered")]


def test_mark_answered_needs_a_team_reply_after_the_inquiry(memory_db):
    t = now() - timedelta(hours=1)
    cid = conv(memory_db, "human", t, start=t - 2 * EPS)
    team_message(memory_db, cid, "An older team message", t - EPS)
    _, iid = waiting_inquiry(memory_db, cid, t)

    r = mark(cid, iid)

    assert r.status_code == 409
    assert "reply" in r.json()["detail"]
    assert inquiry_row(memory_db, iid) == ("waiting", None, False, False)


def test_mark_answered_only_once_and_only_in_its_own_conversation(memory_db):
    t = now() - timedelta(hours=1)
    cid = conv(memory_db, "human", t, start=t - EPS)
    other = conv(memory_db)
    _, iid = waiting_inquiry(memory_db, cid, t)
    team_message(memory_db, cid, "Done.", t + EPS)

    assert mark(other, iid).status_code == 404
    assert mark(cid, 999999).status_code == 404
    assert mark("abc", iid).status_code == 404
    assert mark(cid, "abc").status_code == 404
    assert mark(cid, iid).status_code == 200
    again = mark(cid, iid)
    assert again.status_code == 409 and isinstance(again.json()["detail"], str)


def test_detail_gives_each_inquiry_its_time(memory_db):
    t = now() - timedelta(hours=1)
    cid = conv(memory_db, start=t - EPS)
    _, iid = waiting_inquiry(memory_db, cid, t)

    (got,) = client.get(f"/admin/conversations/{cid}").json()["inquiries"]

    assert got["inquiry_id"] == iid
    assert datetime.fromisoformat(got["created_at"]) == t
