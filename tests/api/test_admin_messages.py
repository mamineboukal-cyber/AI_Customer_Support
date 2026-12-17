"""messages.by_admin: stored by the admin answer path, exposed by the three message
routes. Throwaway test DB (conftest.py); the model is scripted, no Gemini call."""
import pytest
from fastapi.testclient import TestClient

from app.agent.admin_reply import answer_inquiry
from app.main import app
from tests.api.test_new_messages import add, new_conversation, new_visitor
from tests.services.test_admin_answers import (  # noqa: F401  (model is a fixture)
    ADMIN_ANSWER,
    _conversation,
    _inquiry,
    _ledger,
    model,
    reply,
)

client = TestClient(app)


@pytest.fixture
def delivered(memory_db, model):
    """A conversation with a bot reply, then an admin answer delivered to it."""
    visitor = new_visitor(memory_db)
    cid, session, _ = new_conversation(memory_db, visitor, [
        ("user", "Do you have a loyalty program?"),
        ("assistant", "We will check and come back to you.", "inquiry"),
    ])
    ledger = _ledger(memory_db)
    _inquiry(memory_db, ledger, cid)
    model(reply("Yes! Members get 10% off after their third order."))
    answer_inquiry(ledger, ADMIN_ANSWER)
    add(memory_db, cid, "assistant", "Anything else?")  # a normal bot reply afterwards
    return memory_db, visitor, cid, session, ledger


def by_admin(messages):
    return [(m["text"], m["by_admin"]) for m in messages if m["role"] == "assistant"]


EXPECTED = [
    ("We will check and come back to you.", False),
    ("Yes! Members get 10% off after their third order.", True),
    ("Anything else?", False),
]


def test_store_marks_the_delivered_reply_as_by_admin(delivered):
    db, _, cid, _, _ = delivered

    assert db.execute(
        "SELECT content, role, reply_kind, by_admin FROM messages WHERE conversation_id = %s "
        "AND role = 'assistant' ORDER BY id", (cid,)
    ).fetchall() == [
        ("We will check and come back to you.", "assistant", "inquiry", False),
        ("Yes! Members get 10% off after their third order.", "assistant", "normal", True),
        ("Anything else?", "assistant", "normal", False),
    ]


def test_conversation_detail_exposes_by_admin(delivered):
    _, _, cid, _, _ = delivered

    body = client.get(f"/admin/conversations/{cid}").json()

    assert by_admin(body["messages"]) == EXPECTED
    assert all(m["by_admin"] is False for m in body["messages"] if m["role"] == "user")


def test_inquiry_detail_exposes_by_admin(delivered):
    _, _, _, _, ledger = delivered

    (entry,) = client.get(f"/admin/inquiries/{ledger}").json()["inquiries"]

    assert by_admin(entry["messages"]) == EXPECTED


def test_customer_messages_route_exposes_by_admin(delivered):
    _, visitor, _, session, _ = delivered

    body = client.get(f"/chat/{session}/messages", params={"visitor_id": str(visitor)}).json()

    assert by_admin(body["messages"]) == EXPECTED
