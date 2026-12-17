"""Admin answer path against Gemini, on the throwaway test DB.
Run with: pytest -m live -s -k test_admin_reply"""
import re
import time

import pytest

pytestmark = pytest.mark.live

ADMIN_ANSWER = "Yes, members get 10% off after the third order"

# (customer question, our earlier promise, words that must appear, words that must not)
CASES = {
    "english": (
        "Do you have a loyalty program?",
        "We will check and come back to you.",
        ["10%", "third", "order"],
        ["student", "free"],
    ),
    "french": (
        "Avez-vous un programme de fidélité ?",
        "Nous allons vérifier et revenir vers vous.",
        ["10", "%", "troisième", "commande"],
        ["student", "free", "étudiant", "gratuit"],
    ),
}


@pytest.mark.parametrize("case", CASES)
def test_admin_reply(memory_db, case):
    from app.services.admin_answers import answer_inquiry

    question, promise, must, must_not = CASES[case]
    db = memory_db
    conversation = db.execute(
        "INSERT INTO conversations DEFAULT VALUES RETURNING id"
    ).fetchone()[0]
    for role, text, kind in (("user", question, None), ("assistant", promise, "inquiry")):
        db.execute(
            "INSERT INTO messages (conversation_id, role, content, reply_kind) "
            "VALUES (%s, %s, %s, %s)",
            (conversation, role, text, kind),
        )
    ledger = db.execute(
        "INSERT INTO unanswered_questions (question, normalized_question) "
        "VALUES ('loyalty program', 'loyalty program') RETURNING id"
    ).fetchone()[0]
    db.execute(
        "INSERT INTO admin_inquiries (unanswered_question_id, conversation_id) VALUES (%s, %s)",
        (ledger, conversation),
    )

    [result] = answer_inquiry(ledger, ADMIN_ANSWER)
    time.sleep(10)  # free-tier rate limit
    print(f"\n  customer: {question}\n  admin: {ADMIN_ANSWER}\n"
          f"  [{result.status}] {result.reply or result.error}")

    assert result.status == "delivered", result.error
    reply = result.reply.lower()
    assert all(w in reply for w in must), f"expected {must}, got: {result.reply}"
    assert not any(w in reply for w in must_not), f"forbidden word in: {result.reply}"
    assert set(re.findall(r"\d+", reply)) <= {"10"}, f"other numbers in: {result.reply}"


def test_saved_answer_answers_a_later_customer(memory_db):
    """An admin answers with "save to the knowledge base"; a NEW customer then asks the
    same thing in other words and gets the answer directly, with no inquiry.
    The seed documents are ingested into the throwaway DB, so the saved answer has to
    win the search against them. Run with: pytest -m live -s -k saved_answer"""
    from app.ingestion.ingest_folder import KNOWLEDGE_BASE, ingest_folder
    from app.rag.answer import chat_turn
    from app.services.admin_answers import answer_inquiry

    db = memory_db
    ingest_folder(KNOWLEDGE_BASE, None, db)
    conversation = db.execute("INSERT INTO conversations DEFAULT VALUES RETURNING id").fetchone()[0]
    for role, text, kind in (
        ("user", "Do you have a loyalty program?", None),
        ("assistant", "We will check and come back to you.", "inquiry"),
    ):
        db.execute(
            "INSERT INTO messages (conversation_id, role, content, reply_kind) "
            "VALUES (%s, %s, %s, %s)",
            (conversation, role, text, kind),
        )
    ledger = db.execute(
        "INSERT INTO unanswered_questions (question, normalized_question) "
        "VALUES ('loyalty program', 'loyalty program') RETURNING id"
    ).fetchone()[0]
    db.execute(
        "INSERT INTO admin_inquiries (unanswered_question_id, conversation_id) VALUES (%s, %s)",
        (ledger, conversation),
    )
    results = answer_inquiry(ledger, ADMIN_ANSWER, save_to_knowledge=True)
    assert results.saved_to_knowledge, results.save_skipped_reason  # the answer covers it
    time.sleep(10)  # free-tier rate limit

    turn = chat_turn("Do regular customers get any discount or rewards?")
    time.sleep(10)
    print(f"\n  new customer: Do regular customers get any discount or rewards?\n"
          f"  [{turn.reply_kind}] {turn.reply}")

    assert turn.reply_kind == "normal", turn.reply
    assert "10" in turn.reply and "%" in turn.reply, turn.reply
    assert db.execute("SELECT count(*) FROM admin_inquiries").fetchone() == (1,)  # no new one
