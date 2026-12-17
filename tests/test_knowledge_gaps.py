"""Knowledge gaps (app/services/knowledge_gaps.py, GET /admin/knowledge-gaps): the questions
the bot could not answer, from inquiries and thumbs-down replies (a handoff alone is
not a gap), grouped by topic. Throwaway test DB (conftest.py); a fake embedder, no model."""
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import knowledge_gaps as gaps_module
from app.services.knowledge_gaps import group_by_meaning, group_by_text, knowledge_gaps

client = TestClient(app)
NOW = datetime.now(UTC)

# Each word picks one axis: texts sharing their first word are "the same meaning".
AXES = {"delivery": 0, "shipping": 0, "refund": 1, "return": 1, "loyalty": 2, "warranty": 3}


def fake_embed(texts):
    vectors = np.zeros((len(texts), 8))
    for row, text in enumerate(texts):
        vectors[row, AXES.get(text.lower().split()[0], 7)] = 1.0
    return vectors


@pytest.fixture
def db(memory_db):
    return memory_db


def conversation(db):
    return db.execute("INSERT INTO conversations DEFAULT VALUES RETURNING id").fetchone()[0]


def message(db, conversation_id, role, content, *, reply_kind=None, rating=None,
            rated_at=None, by_admin=False, at=None):
    return db.execute(
        "INSERT INTO messages (conversation_id, role, content, reply_kind, rating, rated_at, "
        "by_admin, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (conversation_id, role, content,
         reply_kind or ("normal" if role == "assistant" else None),
         rating, rated_at, by_admin, at or NOW),
    ).fetchone()[0]


def ledger(db, question, status="pending", answer=None):
    return db.execute(
        "INSERT INTO unanswered_questions (question, normalized_question, status, "
        "approved_answer) VALUES (%s, %s, %s, %s) RETURNING id",
        (question, question.lower(), status, answer),
    ).fetchone()[0]


def inquiry(db, conversation_id, ledger_id, message_id, at=None):
    db.execute(
        "INSERT INTO admin_inquiries (unanswered_question_id, conversation_id, message_id, "
        "created_at) VALUES (%s, %s, %s, %s)",
        (ledger_id, conversation_id, message_id, at or NOW),
    )


def asked_with_inquiry(db, text, topic, ledger_id=None, at=None):
    c = conversation(db)
    m = message(db, c, "user", text, at=at)
    message(db, c, "assistant", "I'll check and come back to you.", reply_kind="inquiry", at=at)
    ledger_id = ledger_id or ledger(db, topic)
    inquiry(db, c, ledger_id, m, at)
    return c, m, ledger_id


def asked_with_handoff(db, text, at=None):
    c = conversation(db)
    m = message(db, c, "user", text, at=at)
    message(db, c, "assistant", "Someone from the team will reply.", reply_kind="handoff", at=at)
    return c, m


def asked_with_thumbs_down(db, text, rated_at=None):
    c = conversation(db)
    m = message(db, c, "user", text)
    message(db, c, "assistant", "An answer.", rating=-1, rated_at=rated_at or NOW)
    return c, m


def test_inquiries_and_thumbs_down_are_gaps(db):
    c1, m1, l1 = asked_with_inquiry(db, "Do you have a loyalty card?", "loyalty program")
    c2, m2 = asked_with_thumbs_down(db, "warranty on a broken screen")
    c3, m3 = asked_with_thumbs_down(db, "refund to my card?")

    result = knowledge_gaps(embed=fake_embed)

    assert (result["grouping"], result["total"], result["truncated"]) == ("meaning", 3, False)
    by_topic = {g["topic"]: g for g in result["groups"]}
    assert set(by_topic) == {"loyalty program", "warranty on a broken screen", "refund to my card?"}
    loyalty = by_topic["loyalty program"]
    assert loyalty["reasons"] == {"inquiry": 1, "handoff": 0, "thumbs_down": 0}
    assert loyalty["ledger_ids"] == [l1]
    assert loyalty["questions"][0] | {"asked_at": None} == {
        "text": "Do you have a loyalty card?", "reasons": ["inquiry"],
        "conversation_id": c1, "message_id": m1, "asked_at": None,
    }
    assert by_topic["warranty on a broken screen"]["questions"][0]["message_id"] == m2
    assert by_topic["refund to my card?"]["reasons"]["thumbs_down"] == 1
    assert by_topic["refund to my card?"]["questions"][0]["conversation_id"] == c3


def test_the_question_is_the_customer_message_the_reply_answered(db):
    c = conversation(db)
    message(db, c, "user", "hello")
    message(db, c, "assistant", "Hi! How can I help?")
    asked = message(db, c, "user", "warranty for a laptop bought abroad?")
    message(db, c, "assistant", "An answer.", rating=-1, rated_at=NOW)
    message(db, c, "user", "thanks")

    (group,) = knowledge_gaps(embed=fake_embed)["groups"]

    assert group["questions"][0]["message_id"] == asked
    assert group["questions"][0]["text"] == "warranty for a laptop bought abroad?"


def test_one_message_with_two_reasons_is_one_gap(db):
    c = conversation(db)
    m = message(db, c, "user", "refund after 30 days?")
    message(db, c, "assistant", "I'll check.", reply_kind="inquiry", rating=-1, rated_at=NOW)
    inquiry(db, c, ledger(db, "refund after 30 days"), m)

    result = knowledge_gaps(embed=fake_embed)

    assert result["total"] == 1
    (group,) = result["groups"]
    assert group["questions"][0]["reasons"] == ["inquiry", "thumbs_down"]
    assert group["reasons"] == {"inquiry": 1, "handoff": 0, "thumbs_down": 1}


def test_a_handoff_alone_is_not_a_gap(db):
    # A complaint or a request for a person is handed over, not a missing document.
    asked_with_handoff(db, "My order arrived damaged, I want to speak to a real person")
    asked_with_handoff(db, "I want a human")

    result = knowledge_gaps(embed=fake_embed)

    assert (result["total"], result["groups"]) == (0, [])


def test_a_handoff_is_still_a_reason_next_to_another_one(db):
    c = conversation(db)
    m = message(db, c, "user", "warranty on a phone bought in Spain?")
    message(db, c, "assistant", "The team will reply.", reply_kind="handoff", rating=-1,
            rated_at=NOW)

    (group,) = knowledge_gaps(embed=fake_embed)["groups"]

    assert group["questions"][0]["message_id"] == m
    assert group["questions"][0]["reasons"] == ["handoff", "thumbs_down"]
    assert group["reasons"] == {"inquiry": 0, "handoff": 1, "thumbs_down": 1}


def test_a_handoff_whose_inquiry_was_answered_is_not_a_gap(db):
    c, m, answered = asked_with_inquiry(db, "loyalty card?", "loyalty program")
    message(db, c, "assistant", "The team will reply.", reply_kind="handoff")
    db.execute(
        "INSERT INTO document_chunks (unanswered_question_id, content, chunk_index, "
        "embedding, embedding_model) VALUES (%s, 'Q/A', 0, %s, 'm')",
        (answered, np.ones(384) / np.sqrt(384)),
    )

    assert knowledge_gaps(embed=fake_embed)["total"] == 0


def test_handoffs_do_not_take_the_places_of_real_gaps(db, monkeypatch):
    # The query keeps the newest MAX_GAPS * 3 rows: newer handoffs must not push an
    # older real gap out of them.
    monkeypatch.setattr(gaps_module, "MAX_GAPS", 2)
    asked_with_thumbs_down(db, "refund to my card?", rated_at=NOW - timedelta(days=1))
    for k in range(8):
        asked_with_handoff(db, f"complaint number {k}")

    result = knowledge_gaps(embed=fake_embed)

    assert [g["topic"] for g in result["groups"]] == ["refund to my card?"]


def test_count_is_customer_messages_and_conversations_are_distinct(db):
    # One customer asks the same thing 3 times in one conversation and rates each reply
    # down, another customer asks it once: 4 messages from 2 conversations. The
    # Inquiries pages would count conversations (one inquiry per conversation).
    c = conversation(db)
    for _ in range(3):
        message(db, c, "user", "refund to my card?")
        message(db, c, "assistant", "An answer.", rating=-1, rated_at=NOW)
    asked_with_thumbs_down(db, "refund to my card?")

    (group,) = knowledge_gaps(embed=fake_embed)["groups"]

    assert (group["count"], group["conversations"]) == (4, 2)
    assert len(group["questions"]) == 4


def test_answered_and_ignored_inquiries_are_not_gaps(db):
    _, _, answered = asked_with_inquiry(db, "loyalty card?", "loyalty program")
    db.execute(
        "INSERT INTO document_chunks (unanswered_question_id, content, chunk_index, "
        "embedding, embedding_model) VALUES (%s, 'Q/A', 0, %s, 'm')",
        (answered, np.ones(384) / np.sqrt(384)),
    )
    ignored = ledger(db, "spam", status="ignored")
    asked_with_inquiry(db, "buy cheap followers", "spam", ledger_id=ignored)

    assert knowledge_gaps(embed=fake_embed)["groups"] == []


def test_admin_replies_and_old_gaps_are_left_out(db):
    c = conversation(db)
    message(db, c, "user", "where is my order?")
    message(db, c, "assistant", "The team took it.", reply_kind="handoff", by_admin=True)
    asked_with_inquiry(db, "delivery to Agadir?", "delivery to Agadir",
                       at=NOW - timedelta(days=40))
    asked_with_thumbs_down(db, "refund?", rated_at=NOW - timedelta(days=40))

    assert knowledge_gaps(embed=fake_embed)["total"] == 0
    assert knowledge_gaps(days=60, embed=fake_embed)["total"] == 2


def test_gaps_with_the_same_meaning_are_one_group_sorted_by_count(db):
    asked_with_thumbs_down(db, "delivery to Agadir?")
    asked_with_thumbs_down(db, "shipping to Agadir, how long?")
    asked_with_thumbs_down(db, "delivery time for Oujda")
    asked_with_thumbs_down(db, "refund on a gift?")

    groups = knowledge_gaps(embed=fake_embed)["groups"]

    assert [g["count"] for g in groups] == [3, 1]
    assert groups[0]["reasons"] == {"inquiry": 0, "handoff": 0, "thumbs_down": 3}
    assert groups[0]["conversations"] == 3
    assert groups[0]["topic"] == "delivery to Agadir?"  # the shortest of equals


def test_gaps_of_one_inquiry_question_stay_together(db):
    # Different words, but the same ledger question: one group, named after it.
    _, _, l1 = asked_with_inquiry(db, "loyalty card?", "loyalty program")
    asked_with_inquiry(db, "warranty points for buying often?", "loyalty program", ledger_id=l1)

    (group,) = knowledge_gaps(embed=fake_embed)["groups"]

    assert (group["count"], group["topic"], group["ledger_ids"]) == (2, "loyalty program", [l1])


def test_without_the_model_gaps_are_grouped_by_their_text(db):
    asked_with_thumbs_down(db, "Delivery to Agadir?")
    asked_with_thumbs_down(db, "delivery to agadir")
    asked_with_thumbs_down(db, "shipping to Agadir")

    def broken(texts):
        raise RuntimeError("model not loaded")

    result = knowledge_gaps(embed=broken)

    assert result["grouping"] == "exact"
    assert sorted(g["count"] for g in result["groups"]) == [1, 2]


def test_grouping_functions_on_their_own():
    def gap(text, ledger_id=None, topic=None):
        return {"question": text, "topic": topic, "ledger_id": ledger_id}

    gaps = [gap("delivery a"), gap("refund b"), gap("shipping c"), gap("x", 1, "loyalty"),
            gap("y", 1, "loyalty")]

    assert [[g["question"] for g in group] for group in group_by_meaning(gaps, fake_embed)] == [
        ["delivery a", "shipping c"], ["refund b"], ["x", "y"],
    ]
    assert group_by_meaning([], fake_embed) == []
    assert len(group_by_text(gaps)) == 4


def test_a_long_topic_is_shortened(db):
    asked_with_thumbs_down(db, "warranty " + "very " * 40 + "long question")

    (group,) = knowledge_gaps(embed=fake_embed)["groups"]

    assert len(group["topic"]) == gaps_module.TOPIC_MAX_CHARS and group["topic"].endswith("…")


def test_the_admin_route(db, monkeypatch):
    monkeypatch.setattr(gaps_module, "_default_embed", fake_embed)
    c, m = asked_with_thumbs_down(db, "warranty on a used phone?")

    response = client.get("/admin/knowledge-gaps", params={"days": 7})

    assert response.status_code == 200
    body = response.json()
    assert (body["days"], body["total"], body["grouping"]) == (7, 1, "meaning")
    question = body["groups"][0]["questions"][0]
    assert (question["conversation_id"], question["message_id"]) == (c, m)


@pytest.mark.parametrize("days", ["0", "366", "abc"])
def test_the_admin_route_refuses_a_wrong_period(db, days):
    assert client.get("/admin/knowledge-gaps", params={"days": days}).status_code == 422


def test_the_admin_route_needs_the_admin(db, monkeypatch):
    from app.core.auth import require_admin

    monkeypatch.setenv("ADMIN_USERNAME", "owner")
    monkeypatch.setenv("ADMIN_PASSWORD", "correct horse")
    monkeypatch.setenv("ADMIN_SECRET_KEY", "k" * 40)
    app.dependency_overrides.pop(require_admin, None)
    assert client.get("/admin/knowledge-gaps").status_code == 401
