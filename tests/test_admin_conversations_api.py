"""/admin/visitors and /admin/conversations routes, and the around-the-inquiry window of
GET /admin/inquiries/{id}, against the throwaway test DB (conftest.py). No Gemini call."""
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
MINUTE = timedelta(minutes=1)


def visitor(db, created_at=T0):
    return db.execute(
        "INSERT INTO visitors (created_at) VALUES (%s) RETURNING id", (created_at,)
    ).fetchone()[0]


def conversation(db, owner, turns, start=T0):
    """turns: (role, text) or (role, text, reply_kind). Message i is saved at
    start + i minutes; the conversation itself at start."""
    cid = db.execute(
        "INSERT INTO conversations (visitor_id, started_at) VALUES (%s, %s) RETURNING id",
        (owner, start),
    ).fetchone()[0]
    for i, turn in enumerate(turns):
        role, text = turn[:2]
        kind = turn[2] if len(turn) > 2 else ("normal" if role == "assistant" else None)
        db.execute(
            "INSERT INTO messages (conversation_id, role, content, reply_kind, created_at) "
            "VALUES (%s, %s, %s, %s, %s)",
            (cid, role, text, kind, start + i * MINUTE),
        )
    return cid


def chat(n, start_with="user"):
    """n alternating messages named m0, m1, ..."""
    other = "assistant" if start_with == "user" else "user"
    return [(start_with if i % 2 == 0 else other, f"m{i}") for i in range(n)]


def snapshot(db):
    return [db.execute(f"SELECT * FROM {t} ORDER BY 1").fetchall()
            for t in ("visitors", "conversations", "messages", "admin_inquiries")]


# ------------------------------------------------------------------ GET /admin/visitors

def test_visitors_on_an_empty_database(memory_db):
    response = client.get("/admin/visitors")

    assert response.status_code == 200, response.text
    assert response.json() == {"total": 0, "limit": 20, "offset": 0, "visitors": []}


@pytest.fixture
def people(memory_db):
    """a: 2 conversations, the older one has a handoff, the newer an inquiry and a handoff.
    b: 1 conversation, more recent than a's. c: a visitor who never wrote.
    anon: two conversations with no visitor (old data), one with an error reply."""
    db = memory_db
    ids = {k: visitor(db, T0 - timedelta(days=1)) for k in ("a", "b", "c")}
    conversation(db, ids["a"], [
        ("user", "hi"), ("assistant", "?", "handoff"), ("user", "ok"), ("assistant", "x", "normal"),
    ], start=T0)  # T0 .. T0+3
    conversation(db, ids["a"], [
        ("user", "q"), ("assistant", "we will check", "inquiry"),
        ("user", "q2"), ("assistant", "?", "handoff"),
    ], start=T0 + timedelta(hours=2))  # +2h .. +2h3m
    conversation(db, ids["b"], [("user", "hello"), ("assistant", "hi")], start=T0 + timedelta(hours=5))
    conversation(db, None, [("user", "old"), ("assistant", "boom", "error")], start=T0 + timedelta(hours=3))
    conversation(db, None, [("user", "older"), ("assistant", "ok")], start=T0 - timedelta(hours=9))
    return ids


def test_visitors_have_counts_activity_and_come_most_recent_first(people):
    body = client.get("/admin/visitors").json()

    assert body["total"] == 4  # a, b, c and the anonymous group
    b, anon, a, c = body["visitors"]
    assert b["id"] == str(people["b"])
    assert (b["conversations"], b["messages"], b["handoffs"], b["inquiries"]) == (1, 2, 0, 0)
    assert anon["id"] is None  # one entry for every conversation without a visitor
    assert (anon["conversations"], anon["messages"], anon["handoffs"], anon["inquiries"]) == (2, 4, 0, 0)
    assert a["id"] == str(people["a"])
    assert (a["conversations"], a["messages"], a["handoffs"], a["inquiries"]) == (2, 8, 2, 1)
    assert datetime.fromisoformat(a["first_activity"]) == T0
    assert datetime.fromisoformat(a["last_activity"]) == T0 + timedelta(hours=2, minutes=3)
    assert datetime.fromisoformat(anon["first_activity"]) == T0 - timedelta(hours=9)
    assert datetime.fromisoformat(anon["last_activity"]) == T0 + timedelta(hours=3, minutes=1)
    # a visitor without any conversation is not hidden: activity is when it was created
    assert c["id"] == str(people["c"])
    assert (c["conversations"], c["messages"], c["handoffs"], c["inquiries"]) == (0, 0, 0, 0)
    assert datetime.fromisoformat(c["first_activity"]) == T0 - timedelta(days=1)


def test_only_assistant_handoffs_and_inquiries_are_counted(memory_db):
    db = memory_db
    v = visitor(db)
    conversation(db, v, [
        ("user", "u"), ("assistant", "h1", "handoff"), ("user", "u"), ("assistant", "h2", "handoff"),
        ("assistant", "i1", "inquiry"), ("assistant", "n", "normal"), ("assistant", "e", "error"),
    ])
    conversation(db, v, [("assistant", "h3", "handoff")], start=T0 + timedelta(hours=1))

    (entry,) = client.get("/admin/visitors").json()["visitors"]

    assert (entry["messages"], entry["handoffs"], entry["inquiries"]) == (8, 3, 1)


def test_no_anonymous_entry_when_every_conversation_has_a_visitor(memory_db):
    conversation(memory_db, visitor(memory_db), chat(2))

    body = client.get("/admin/visitors").json()

    assert body["total"] == 1
    assert [v["id"] is None for v in body["visitors"]] == [False]


def test_a_visitor_deleted_leaves_its_conversations_in_the_anonymous_group(memory_db):
    v = visitor(memory_db)
    conversation(memory_db, v, chat(2))
    memory_db.execute("DELETE FROM visitors WHERE id = %s", (v,))  # ON DELETE SET NULL

    body = client.get("/admin/visitors").json()

    assert [(e["id"], e["conversations"]) for e in body["visitors"]] == [(None, 1)]


@pytest.fixture
def many(memory_db):
    """25 visitors; visitor k has one conversation whose last message is k hours after T0."""
    ids = []
    for k in range(25):
        v = visitor(memory_db)
        conversation(memory_db, v, chat(2), start=T0 + timedelta(hours=k))
        ids.append(str(v))
    return ids  # oldest first


def test_pagination_defaults_to_20_and_says_the_total(many):
    body = client.get("/admin/visitors").json()

    assert (body["total"], body["limit"], body["offset"]) == (25, 20, 0)
    assert [v["id"] for v in body["visitors"]] == many[::-1][:20]


def test_pages_do_not_overlap_and_cover_everyone(many):
    first = client.get("/admin/visitors?limit=10&offset=0").json()
    second = client.get("/admin/visitors?limit=10&offset=10").json()
    third = client.get("/admin/visitors?limit=10&offset=20").json()

    ids = [v["id"] for page in (first, second, third) for v in page["visitors"]]
    assert ids == many[::-1]
    assert [len(p["visitors"]) for p in (first, second, third)] == [10, 10, 5]
    assert {p["total"] for p in (first, second, third)} == {25}


def test_the_largest_page_is_100_and_an_offset_past_the_end_is_empty(many):
    assert len(client.get("/admin/visitors?limit=100").json()["visitors"]) == 25
    body = client.get("/admin/visitors?offset=25").json()
    assert (body["total"], body["visitors"]) == (25, [])


@pytest.mark.parametrize("query", [
    "limit=0", "limit=101", "limit=-1", "limit=abc", "limit=", "offset=-1", "offset=x", "limit=1.5",
])
def test_bad_limits_are_refused_with_a_detail_message(memory_db, query):
    response = client.get(f"/admin/visitors?{query}")

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)
    assert response.json()["detail"].startswith("invalid request: ")


def test_ties_in_activity_are_ordered_the_same_way_every_time(memory_db):
    for _ in range(4):
        conversation(memory_db, visitor(memory_db), chat(2))  # identical activity time

    first = [v["id"] for v in client.get("/admin/visitors").json()["visitors"]]
    again = [v["id"] for v in client.get("/admin/visitors?limit=2&offset=2").json()["visitors"]]

    assert first[2:] == again
    assert first == sorted(first)


# ------------------------------------------------- GET /admin/visitors/{id}/conversations

def test_a_visitors_conversations_newest_first_with_preview_and_counts(memory_db):
    db = memory_db
    v, other = visitor(db), visitor(db)
    old = conversation(db, v, [("user", "first question"), ("assistant", "?", "handoff")], start=T0)
    new = conversation(db, v, [
        ("assistant", "welcome"), ("user", "x" * 150), ("assistant", "we will check", "inquiry"),
        ("user", "later"), ("assistant", "?", "handoff"),
    ], start=T0 + timedelta(days=1))
    silent = conversation(db, v, [], start=T0 + timedelta(hours=12))
    conversation(db, other, chat(2))  # someone else's: never listed

    response = client.get(f"/admin/visitors/{v}/conversations")

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["visitor_id"], body["total"]) == (str(v), 3)
    got_new, got_silent, got_old = body["conversations"]
    assert [got_new["id"], got_silent["id"], got_old["id"]] == [new, silent, old]
    assert got_new["messages"] == 5
    assert got_new["preview"] == "x" * 100  # the first CUSTOMER message, cut to 100 characters
    assert (got_new["handoffs"], got_new["inquiries"]) == (1, 1)
    assert datetime.fromisoformat(got_new["first_message"]) == T0 + timedelta(days=1)
    assert datetime.fromisoformat(got_new["last_message"]) == T0 + timedelta(days=1, minutes=4)
    assert uuid.UUID(got_new["session_id"])
    assert (got_silent["messages"], got_silent["preview"], got_silent["first_message"],
            got_silent["last_message"]) == (0, None, None, None)
    assert (got_old["preview"], got_old["handoffs"], got_old["inquiries"]) == ("first question", 1, 0)


def test_a_short_preview_is_not_padded_or_marked(memory_db):
    v = visitor(memory_db)
    conversation(memory_db, v, [("user", "y" * 100), ("assistant", "ok")])

    (c,) = client.get(f"/admin/visitors/{v}/conversations").json()["conversations"]

    assert c["preview"] == "y" * 100


def test_the_word_null_lists_the_conversations_without_a_visitor(memory_db):
    db = memory_db
    v = visitor(db)
    conversation(db, v, chat(2), start=T0)
    a = conversation(db, None, [("user", "old one"), ("assistant", "?", "handoff")], start=T0)
    b = conversation(db, None, chat(2), start=T0 + timedelta(hours=1))

    body = client.get("/admin/visitors/null/conversations").json()

    assert body["visitor_id"] is None
    assert [c["id"] for c in body["conversations"]] == [b, a]
    assert body["conversations"][1]["handoffs"] == 1


def test_null_with_no_anonymous_conversations_is_empty_not_missing(memory_db):
    response = client.get("/admin/visitors/null/conversations")

    assert response.status_code == 200, response.text
    assert response.json() == {"visitor_id": None, "total": 0, "conversations": []}


@pytest.mark.parametrize("bad", [
    str(uuid.UUID(int=12345)), "abc", "NULL", "None", "0", "１２３", "{" + str(uuid.UUID(int=1)) + "}",
    uuid.UUID(int=1).hex, "x" * 36, "9" * 40,
])
def test_an_unknown_or_malformed_visitor_is_404(memory_db, bad):
    visitor(memory_db)

    response = client.get(f"/admin/visitors/{bad}/conversations")

    assert response.status_code == 404
    assert response.json() == {"detail": f"visitor {bad} not found"}


# ------------------------------------------------------- GET /admin/conversations/{id}

def test_a_whole_conversation_in_order_with_its_inquiries(memory_db):
    db = memory_db
    v = visitor(db)
    cid = conversation(db, v, [
        ("user", "Do you have a loyalty program?"),
        ("assistant", "We will check and come back to you.", "inquiry"),
        ("user", "Where are you located?"),
        ("assistant", "Sorry, a human will help.", "handoff"),
    ])
    other = conversation(db, v, chat(2))
    ledger = db.execute(
        "INSERT INTO unanswered_questions (question, normalized_question) "
        "VALUES ('loyalty program', 'loyalty program') RETURNING id").fetchone()[0]
    inquiry = db.execute(
        "INSERT INTO admin_inquiries (unanswered_question_id, conversation_id, status) "
        "VALUES (%s, %s, 'waiting') RETURNING id", (ledger, cid)).fetchone()[0]
    db.execute("INSERT INTO admin_inquiries (unanswered_question_id, conversation_id) VALUES (%s, %s)",
               (ledger, other))

    response = client.get(f"/admin/conversations/{cid}")

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["id"], body["visitor_id"]) == (cid, str(v))
    assert uuid.UUID(body["session_id"])
    assert [(m["role"], m["text"], m["reply_kind"]) for m in body["messages"]] == [
        ("user", "Do you have a loyalty program?", None),
        ("assistant", "We will check and come back to you.", "inquiry"),
        ("user", "Where are you located?", None),
        ("assistant", "Sorry, a human will help.", "handoff"),
    ]
    ids = [m["id"] for m in body["messages"]]
    assert ids == sorted(ids)
    assert datetime.fromisoformat(body["messages"][2]["created_at"]) == T0 + 2 * MINUTE
    (got,) = body["inquiries"]
    assert datetime.fromisoformat(got.pop("created_at"))  # when it was raised
    assert got == {"inquiry_id": inquiry, "ledger_id": ledger, "topic": "loyalty program",
                   "status": "waiting"}


def test_a_conversation_without_inquiries_or_messages_or_visitor(memory_db):
    cid = conversation(memory_db, None, [])

    body = client.get(f"/admin/conversations/{cid}").json()

    assert (body["visitor_id"], body["messages"], body["inquiries"]) == (None, [], [])


@pytest.mark.parametrize("bad", ["999", "0", "-1", "abc", "1.5", "9" * 30, "１", "null"])
def test_an_unknown_or_malformed_conversation_is_404(memory_db, bad):
    conversation(memory_db, None, chat(2))

    response = client.get(f"/admin/conversations/{bad}")

    assert response.status_code == 404
    assert response.json() == {"detail": f"conversation {bad} not found"}


def test_reading_changes_nothing(people):
    from tests.conftest import TEST_DB, _connect

    db = _connect(TEST_DB)
    before = snapshot(db)
    for url in ("/admin/visitors", "/admin/visitors/null/conversations",
                f"/admin/visitors/{people['a']}/conversations", "/admin/conversations/1"):
        assert client.get(url).status_code == 200
    assert snapshot(db) == before
    db.close()


# ---------------------------- GET /admin/inquiries/{id}: messages around the inquiry

def raised(db, turns, trigger, extra_ledgers=0):
    """A conversation of `turns` (message i at T0 + i minutes) whose inquiry was recorded
    just BEFORE message `trigger` was saved, like chat_turn does. Returns its inquiry's
    entry of GET /admin/inquiries/{ledger}."""
    cid = conversation(db, visitor(db), turns)
    ledger = db.execute(
        "INSERT INTO unanswered_questions (question, normalized_question) "
        "VALUES ('loyalty program', 'loyalty program') RETURNING id").fetchone()[0]
    db.execute(
        "INSERT INTO admin_inquiries (unanswered_question_id, conversation_id, created_at) "
        "VALUES (%s, %s, %s)", (ledger, cid, T0 + trigger * MINUTE - timedelta(seconds=5)))
    (entry,) = client.get(f"/admin/inquiries/{ledger}").json()["inquiries"]
    return entry


def shown(entry):
    return [(m["text"], m["triggered_inquiry"]) for m in entry["messages"]]


def test_window_in_the_middle_of_a_long_conversation(memory_db):
    # 21 messages; the customer raised the inquiry with m10 and kept talking until m20
    entry = raised(memory_db, chat(21), trigger=10)

    assert shown(entry) == [(f"m{i}", i == 10) for i in range(7, 14)]  # 3 before, 3 after
    assert all(m["role"] == ("user" if int(m["text"][1:]) % 2 == 0 else "assistant")
               for m in entry["messages"])
    assert entry["messages"][0]["id"] < entry["messages"][-1]["id"]
    assert entry["messages"][3]["created_at"]


def test_window_at_the_very_start(memory_db):
    entry = raised(memory_db, chat(21), trigger=0)

    assert shown(entry) == [(f"m{i}", i == 0) for i in range(0, 4)]  # nothing before it


def test_window_close_to_the_start_keeps_the_messages_that_exist(memory_db):
    entry = raised(memory_db, chat(21), trigger=2)

    assert shown(entry) == [(f"m{i}", i == 2) for i in range(0, 6)]


def test_window_at_the_very_end(memory_db):
    entry = raised(memory_db, chat(21), trigger=20)

    assert shown(entry) == [(f"m{i}", i == 20) for i in range(17, 21)]  # nothing after it


def test_window_of_a_short_conversation_is_all_of_it(memory_db):
    entry = raised(memory_db, chat(2), trigger=0)

    assert shown(entry) == [("m0", True), ("m1", False)]


def test_the_trigger_is_the_first_customer_message_after_the_inquiry(memory_db):
    # an assistant message saved between (not in real life) never counts as the trigger
    turns = [("user", "a"), ("assistant", "b"), ("assistant", "c"), ("user", "d"), ("assistant", "e")]
    entry = raised(memory_db, turns, trigger=2)  # inquiry just before the assistant "c"

    assert shown(entry) == [("a", False), ("b", False), ("c", False), ("d", True), ("e", False)]


def test_an_inquiry_after_every_message_marks_the_latest_customer_message(memory_db):
    entry = raised(memory_db, chat(9), trigger=50)  # created long after the last message

    assert shown(entry) == [(f"m{i}", i == 8) for i in range(5, 9)]


def test_a_conversation_without_customer_messages_shows_the_last_six(memory_db):
    entry = raised(memory_db, [("assistant", f"a{i}") for i in range(9)], trigger=0)

    assert shown(entry) == [(f"a{i}", False) for i in range(3, 9)]


def test_each_inquiry_has_its_own_window(memory_db):
    db = memory_db
    cid = conversation(db, visitor(db), chat(21))
    ledger = db.execute(
        "INSERT INTO unanswered_questions (question, normalized_question) "
        "VALUES ('loyalty program', 'loyalty program') RETURNING id").fetchone()[0]
    other_cid = conversation(db, visitor(db), chat(3))
    for conv, minutes in ((cid, 4), (other_cid, 2)):
        db.execute(
            "INSERT INTO admin_inquiries (unanswered_question_id, conversation_id, created_at) "
            "VALUES (%s, %s, %s)", (ledger, conv, T0 + minutes * MINUTE - timedelta(seconds=5)))

    first, second = client.get(f"/admin/inquiries/{ledger}").json()["inquiries"]

    assert shown(first) == [(f"m{i}", i == 4) for i in range(1, 8)] or shown(second) == [
        (f"m{i}", i == 4) for i in range(1, 8)]
    by_conv = {i["conversation_id"]: i for i in (first, second)}
    assert shown(by_conv[other_cid]) == [("m0", False), ("m1", False), ("m2", True)]
