"""Customer ratings (migration 0017): a thumbs up or down on a bot reply, through
PUT /chat/{session}/messages/{id}/rating, shown in GET .../messages, on the admin
conversation page and as the satisfaction rate of GET /admin/stats.
Throwaway test DB (conftest.py); respond() is replaced, so no Gemini call."""
import uuid
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient

import app.agent.respond as rag
from app.main import app
from app.services.dashboard import SATISFACTION_DAYS, stats

client = TestClient(app)


@pytest.fixture
def turn(memory_db, monkeypatch):
    """turn(text): one chat turn with a fixed reply; returns the POST /chat body."""
    monkeypatch.setattr(rag, "respond",
                        lambda question, history=None: rag.AnswerResult(f"reply to {question}"))

    def send(text="Is the K1 in stock?", body=None):
        payload = {"message": text}
        if body:
            payload |= {"session_id": body["session_id"], "visitor_id": body["visitor_id"]}
        return client.post("/chat", json=payload).json()

    return send


def rate(body, rating, message_id=None, visitor_id=None, session_id=None):
    return client.put(
        f"/chat/{session_id or body['session_id']}/messages/"
        f"{message_id or body['reply_message_id']}/rating",
        json={"visitor_id": visitor_id or body["visitor_id"], "rating": rating},
    )


def stored(db, message_id):
    return db.execute(
        "SELECT rating, rated_at IS NOT NULL FROM messages WHERE id = %s", (message_id,)
    ).fetchone()


def test_a_reply_can_be_rated_changed_and_taken_back(memory_db, turn):
    body = turn()

    up = rate(body, "up")
    assert (up.status_code, up.json()) == (200, {"message_id": body["reply_message_id"], "rating": "up"})
    assert stored(memory_db, body["reply_message_id"]) == (1, True)

    assert rate(body, "down").json()["rating"] == "down"
    assert stored(memory_db, body["reply_message_id"]) == (-1, True)

    assert rate(body, None).json()["rating"] is None
    assert stored(memory_db, body["reply_message_id"]) == (None, False)


def test_the_customer_sees_the_rating_in_their_messages(memory_db, turn):
    body = turn()
    rate(body, "down")

    messages = client.get(f"/chat/{body['session_id']}/messages",
                          params={"visitor_id": body["visitor_id"]}).json()["messages"]

    assert [(m["role"], m["rating"]) for m in messages] == [("user", None), ("assistant", "down")]


def test_the_admin_conversation_shows_the_rating(memory_db, turn):
    body = turn()
    rate(body, "up")
    conversation_id = memory_db.execute("SELECT id FROM conversations").fetchone()[0]

    detail = client.get(f"/admin/conversations/{conversation_id}").json()

    assert [m["rating"] for m in detail["messages"]] == [None, "up"]


def test_only_the_conversations_own_visitor_can_rate(memory_db, turn):
    body = turn()
    other = turn("someone else")

    assert rate(body, "up", visitor_id=other["visitor_id"]).status_code == 404
    assert rate(body, "up", session_id=str(uuid.uuid4())).status_code == 404
    # another conversation's reply, with this conversation's ids
    assert rate(body, "up", message_id=other["reply_message_id"]).status_code == 404
    assert stored(memory_db, body["reply_message_id"]) == (None, False)


@pytest.mark.parametrize("which", ["customer", "admin"])
def test_only_a_bot_reply_can_be_rated(memory_db, turn, which):
    body = turn()
    if which == "customer":
        message_id = body["user_message_id"]
    else:
        conversation_id = memory_db.execute("SELECT id FROM conversations").fetchone()[0]
        message_id = client.post(f"/admin/conversations/{conversation_id}/messages",
                                 json={"text": "Hello from the team"}).json()["message"]["id"]

    assert rate(body, "up", message_id=message_id).status_code == 404


@pytest.mark.parametrize("session, message", [
    ("not-a-uuid", "1"), ("{session}", "abc"), ("{session}", "-1"), ("{session}", "0"),
    ("{session}", str(2**63)),
])
def test_malformed_ids_are_the_same_404(memory_db, turn, session, message):
    body = turn()
    response = client.put(f"/chat/{session.format(session=body['session_id'])}/messages/{message}/rating",
                          json={"visitor_id": body["visitor_id"], "rating": "up"})
    assert response.status_code == 404
    assert response.json() == {"detail": "conversation not found"}


@pytest.mark.parametrize("payload", [
    {"rating": "great"}, {"rating": 1}, {}, {"visitor_id": "x", "rating": "up"},
])
def test_a_wrong_body_is_refused(memory_db, turn, payload):
    body = turn()
    payload = {"visitor_id": body["visitor_id"], **payload}
    response = client.put(f"/chat/{body['session_id']}/messages/{body['reply_message_id']}/rating",
                          json=payload)
    assert response.status_code == 422


def test_the_database_refuses_a_rating_on_a_customer_message(memory_db, turn):
    body = turn()
    with pytest.raises(psycopg.errors.CheckViolation):
        memory_db.execute("UPDATE messages SET rating = 1 WHERE id = %s", (body["user_message_id"],))
    with pytest.raises(psycopg.errors.CheckViolation):
        memory_db.execute("UPDATE messages SET rating = 5 WHERE id = %s", (body["reply_message_id"],))


# ---------------------------------------------------------------- satisfaction rate

def _rated(db, rating, rated_at):
    conversation = db.execute("INSERT INTO conversations DEFAULT VALUES RETURNING id").fetchone()[0]
    db.execute(
        "INSERT INTO messages (conversation_id, role, content, reply_kind, rating, rated_at) "
        "VALUES (%s, 'assistant', 'x', 'normal', %s, %s)",
        (conversation, rating, rated_at),
    )


def test_no_rating_means_no_satisfaction_rate(memory_db):
    result = stats()
    assert (result["ratings_up"], result["ratings_down"], result["satisfaction_rate"]) == (0, 0, None)
    assert result["satisfaction_days"] == SATISFACTION_DAYS


def test_the_satisfaction_rate_counts_the_last_30_days(memory_db):
    now = datetime(2026, 7, 31, 12, tzinfo=UTC)
    for rating in (1, 1, 1, -1):
        _rated(memory_db, rating, now - timedelta(days=2))
    _rated(memory_db, -1, now - timedelta(days=SATISFACTION_DAYS + 1))  # too old

    result = stats(now)

    assert (result["ratings_up"], result["ratings_down"], result["satisfaction_rate"]) == (3, 1, 75)


def test_the_stats_route_has_the_new_fields(memory_db, turn):
    body = turn()
    rate(body, "up")

    response = client.get("/admin/stats").json()

    assert (response["ratings_up"], response["satisfaction_rate"]) == (1, 100)
