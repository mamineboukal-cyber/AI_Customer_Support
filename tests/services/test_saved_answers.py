"""Saved answers: answering an inquiry with save_to_knowledge, and the
/admin/saved-answers routes. Throwaway test DB (conftest.py); the reply model is
scripted (the `model` fixture of test_admin_answers.py): no Gemini call.

Embeddings: most tests use fake_embed below, a bag of words hashed into the 384
dimensions and normalized, so cosine similarity is simply word overlap. That keeps
them fast and exact (which chunk is closest is decided by shared words).
test_real_model_finds_a_differently_worded_question uses the real embedding model
(EMBEDDING_MODEL, paraphrase-multilingual-MiniLM-L12-v2 by default) for a question that shares
no words with the saved one."""
import hashlib
import re

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.retrieval import search as search_module
from app.retrieval.embeddings import MODEL_NAME
from app.services import admin_answers, dashboard, saved_answers
from app.services.inquiries import record_inquiry
from tests.services.test_admin_answers import (  # noqa: F401  (model is a fixture)
    ADMIN_ANSWER,
    ASKED,
    _conversation,
    _inquiry,
    _ledger,
    model,
    reply,
)

client = TestClient(app)
TOPIC = "loyalty program"
LONG = "x" * (saved_answers.MAX_LENGTH + 1)


def fake_embed(text):
    vector = np.zeros(384)
    for word in re.findall(r"\w+", text.lower()):
        vector[int(hashlib.sha256(word.encode()).hexdigest(), 16) % 384] += 1.0
    norm = np.linalg.norm(vector)
    return vector / norm if norm else vector


@pytest.fixture
def fake_embeddings(monkeypatch):
    monkeypatch.setattr(saved_answers, "embed", fake_embed)
    monkeypatch.setattr(search_module, "embed_query", fake_embed)


@pytest.fixture
def waiting(memory_db, fake_embeddings):
    """One ledger question with one conversation waiting on it."""
    ledger_id = _ledger(memory_db, topic=TOPIC)
    conversation = _conversation(memory_db, *ASKED)
    _inquiry(memory_db, ledger_id, conversation)
    return ledger_id


def answer(ledger_id, text=ADMIN_ANSWER, **extra):
    return client.post(f"/admin/inquiries/{ledger_id}/answer", json={"text": text, **extra})


def ledger_row(db, ledger_id):
    return db.execute(
        "SELECT status, approved_answer FROM unanswered_questions WHERE id = %s", (ledger_id,)
    ).fetchone()


def saved_chunks(db):
    return db.execute(
        "SELECT unanswered_question_id, document_id, content FROM document_chunks "
        "WHERE unanswered_question_id IS NOT NULL ORDER BY id"
    ).fetchall()


def snapshot(db):
    return [
        db.execute(f"SELECT * FROM {t} ORDER BY id").fetchall()
        for t in ("unanswered_questions", "admin_inquiries", "messages", "document_chunks")
    ]


def document(db, name, chunks, embed=fake_embed):
    """A document with its chunks, as ingestion stores them."""
    document_id = db.execute(
        "INSERT INTO documents (title, category, content, source_name, content_hash) "
        "VALUES (%s, 'c', %s, %s, %s) RETURNING id",
        (name, " ".join(chunks), name, hashlib.sha256(name.encode()).hexdigest()),
    ).fetchone()[0]
    for i, text in enumerate(chunks):
        db.execute(
            "INSERT INTO document_chunks "
            "(document_id, content, chunk_index, embedding, embedding_model) "
            "VALUES (%s, %s, %s, %s, %s)",
            (document_id, text, i, embed(text), MODEL_NAME),
        )
    return document_id


# ------------------------------------------------- answering with save_to_knowledge

def test_saved_answer_is_stored_and_found_by_search(memory_db, waiting, model):
    model(reply("Oui, 10% après la troisième commande."))

    response = answer(waiting, "  Yes, members get 10% off after the third order.  ", save_to_knowledge=True)

    assert response.status_code == 200
    assert response.json()["saved_to_knowledge"] is True
    assert response.json()["save_skipped_reason"] is None
    assert response.json()["delivered"] == 1

    assert ledger_row(memory_db, waiting) == (
        "resolved", "Yes, members get 10% off after the third order."  # trimmed
    )
    assert saved_chunks(memory_db) == [(
        waiting, None,
        "Question: loyalty program\nAnswer: Yes, members get 10% off after the third order.",
    )]
    document(memory_db, "delivery", ["Delivery takes 2 to 4 days across Morocco."])
    found = [text for text, _ in search_module.search("is there a loyalty program for members")]
    assert found[0].startswith("Question: loyalty program")


def test_without_the_flag_nothing_is_saved(memory_db, waiting, model):
    model(reply("Yes."))

    response = answer(waiting)  # the request as the dashboard sent it before

    assert response.status_code == 200
    assert response.json()["saved_to_knowledge"] is False
    assert response.json()["save_skipped_reason"] is None  # saving was not asked
    assert ledger_row(memory_db, waiting) == ("reviewed", None)  # exactly as before
    assert saved_chunks(memory_db) == []


def test_flag_false_is_the_same_as_no_flag(memory_db, waiting, model):
    model(reply("Yes."))
    assert answer(waiting, save_to_knowledge=False).json()["saved_to_knowledge"] is False
    assert ledger_row(memory_db, waiting) == ("reviewed", None)
    assert saved_chunks(memory_db) == []


@pytest.mark.parametrize(
    "text, status, detail",
    [
        ("   ", 400, "the admin answer is empty"),
        (LONG, 400, f"the limit for a saved answer is {saved_answers.MAX_LENGTH}"),
    ],
)
def test_answer_that_cannot_be_saved_writes_and_sends_nothing(memory_db, waiting, model, text, status, detail):
    calls = model()  # no output scripted: any model call would fail the test
    before = snapshot(memory_db)

    response = answer(waiting, text, save_to_knowledge=True)

    assert response.status_code == status
    assert detail in response.json()["detail"]
    assert snapshot(memory_db) == before
    assert calls == []


def test_long_answer_without_saving_is_still_sent(memory_db, waiting, model):
    """The saved-answer limit applies only when saving: answering stays as before."""
    model(reply("Yes."))
    response = answer(waiting, LONG)
    assert response.status_code == 200
    assert response.json()["delivered"] == 1


def test_nothing_waiting_saves_nothing(memory_db, fake_embeddings, model):
    ledger_id = _ledger(memory_db, topic=TOPIC)
    before = snapshot(memory_db)

    response = answer(ledger_id, save_to_knowledge=True)

    assert response.status_code == 409
    assert snapshot(memory_db) == before


def test_unknown_question_is_404_and_saves_nothing(memory_db, fake_embeddings):
    before = snapshot(memory_db)
    assert answer(999, save_to_knowledge=True).status_code == 404
    assert snapshot(memory_db) == before


def test_not_saved_when_no_reply_could_be_written(memory_db, waiting, model):
    """The model failed for every customer: coverage is unknown, so nothing is saved
    (the admin can retry and answer again with saving)."""
    model(RuntimeError("model down"))

    body = answer(waiting, save_to_knowledge=True).json()

    assert body["delivered"] == 0
    assert body["results"][0]["status"] == "failed"
    assert body["saved_to_knowledge"] is False
    assert body["save_skipped_reason"] == admin_answers.SKIP_UNKNOWN
    assert ledger_row(memory_db, waiting) == ("reviewed", None)
    assert saved_chunks(memory_db) == []


def test_answer_that_does_not_cover_the_question_is_not_saved(memory_db, waiting, model):
    model(reply("", covered=False))

    body = answer(waiting, "i updated your knowledge base answer that", save_to_knowledge=True).json()

    assert body["results"][0]["status"] == "not_covered"
    assert body["saved_to_knowledge"] is False
    assert body["save_skipped_reason"] == admin_answers.SKIP_NOT_COVERED
    assert "does not cover the question" in body["save_skipped_reason"]
    assert ledger_row(memory_db, waiting) == ("reviewed", None)  # as without the flag
    assert saved_chunks(memory_db) == []
    # the customer's inquiry is answered-not-delivered exactly as without the flag
    assert memory_db.execute(
        "SELECT status, delivery_error FROM admin_inquiries"
    ).fetchall() == [("answered", admin_answers.NOT_COVERED)]


@pytest.fixture
def two_customers(waiting, memory_db):
    _inquiry(memory_db, waiting, _conversation(memory_db, *ASKED))
    return waiting


@pytest.mark.parametrize(
    "first, second, saved",
    [
        (reply("", covered=False), reply("Oui, 10%."), True),
        (reply("Yes, 10%."), reply("", covered=False), True),
        (RuntimeError("model down"), reply("Yes, 10%."), True),
        (RuntimeError("model down"), reply("", covered=False), False),
        (reply("", covered=False), reply("", covered=False), False),
    ],
    ids=["not-covered-then-covered", "covered-then-not-covered", "failed-then-covered",
         "failed-and-not-covered", "both-not-covered"],
)
def test_mixed_customers_saved_when_at_least_one_reply_is_covered(
    memory_db, two_customers, model, first, second, saved
):
    calls = model(first, second)

    body = answer(two_customers, save_to_knowledge=True).json()

    assert len(calls) == 2  # one model call per customer, none extra for the decision
    assert body["saved_to_knowledge"] is saved
    if saved:
        assert body["save_skipped_reason"] is None
        assert ledger_row(memory_db, two_customers) == ("resolved", ADMIN_ANSWER)
        assert len(saved_chunks(memory_db)) == 1
    else:
        assert body["save_skipped_reason"] == admin_answers.SKIP_NOT_COVERED
        assert ledger_row(memory_db, two_customers) == ("reviewed", None)
        assert saved_chunks(memory_db) == []
    # each customer gets their own result whatever the save decision
    expected = [
        "failed" if isinstance(out, Exception)
        else ("delivered" if out["covered"] else "not_covered")
        for out in (first, second)
    ]
    assert [r["status"] for r in body["results"]] == expected


def test_embedding_failure_writes_nothing_and_sends_nothing(memory_db, two_customers, model, monkeypatch):
    calls = model(reply("Yes, 10%."), reply("", covered=False))

    def broken(text):
        raise RuntimeError("embedding model not available")

    monkeypatch.setattr(saved_answers, "embed", broken)
    before = snapshot(memory_db)

    response = answer(two_customers, save_to_knowledge=True)

    assert response.status_code == 500
    assert "embedding model not available" in response.json()["detail"]
    assert len(calls) == 2  # the replies were written, but none is stored or sent
    # not even the 'reviewed' status or a not-covered result: the save and the status
    # change are one transaction, and replies are stored only after it
    assert snapshot(memory_db) == before
    # still waiting: answering again works
    model(reply("Yes, 10%."), reply("Oui, 10%."))
    monkeypatch.setattr(saved_answers, "embed", fake_embed)
    assert answer(two_customers, save_to_knowledge=True).json()["delivered"] == 2


def test_saving_again_replaces_the_chunk(memory_db, waiting, model):
    model(reply("Yes."), reply("Yes again."))
    answer(waiting, "First answer.", save_to_knowledge=True)
    # a new customer waits on the same question; the admin answers again
    _inquiry(memory_db, waiting, _conversation(memory_db, *ASKED))
    answer(waiting, "Second answer.", save_to_knowledge=True)

    assert saved_chunks(memory_db) == [
        (waiting, None, "Question: loyalty program\nAnswer: Second answer.")
    ]
    assert ledger_row(memory_db, waiting) == ("resolved", "Second answer.")


def test_answering_again_without_the_flag_keeps_the_saved_answer(memory_db, waiting, model):
    model(reply("Yes."), reply("Yes again."))
    answer(waiting, "Saved answer.", save_to_knowledge=True)
    _inquiry(memory_db, waiting, _conversation(memory_db, *ASKED))
    answer(waiting, "Only for this customer.")

    assert ledger_row(memory_db, waiting) == ("resolved", "Saved answer.")
    assert len(saved_chunks(memory_db)) == 1


def test_resolved_question_still_gets_an_inquiry_when_the_bot_raises_one(memory_db, waiting, model):
    """record_inquiry is unchanged: a customer is never left without an answer."""
    model(reply("Yes."))
    answer(waiting, save_to_knowledge=True)
    conversation = _conversation(memory_db, *ASKED)

    assert record_inquiry(conversation, TOPIC) is True
    assert memory_db.execute(
        "SELECT status FROM admin_inquiries WHERE conversation_id = %s", (conversation,)
    ).fetchall() == [("waiting",)]


def test_ignored_question_answered_with_saving_becomes_resolved(memory_db, fake_embeddings, model):
    ledger_id = _ledger(memory_db, topic=TOPIC, status="ignored")
    _inquiry(memory_db, ledger_id, _conversation(memory_db, *ASKED))
    model(reply("Yes."))

    answer(ledger_id, save_to_knowledge=True)

    assert ledger_row(memory_db, ledger_id) == ("resolved", ADMIN_ANSWER)


def test_real_model_finds_a_differently_worded_question(memory_db, model):
    """The real embedding model: the customer's wording shares no word with the saved
    question, and the saved answer still comes first, ahead of the documents."""
    from app.retrieval.embeddings import embed_passages

    ledger_id = _ledger(memory_db, topic="loyalty program")
    _inquiry(memory_db, ledger_id, _conversation(memory_db, *ASKED))
    model(reply("Yes."))
    answer(ledger_id, "Yes: after your third order you get 10% off every order.", save_to_knowledge=True)
    document(memory_db, "catalog", [
        "Wireless Headphones X1. Price: 499 MAD. Stock: 12. Colors: black, white.",
        "Mechanical Keyboard K1. Price: 699 MAD. Stock: 8. Warranty: 12 months.",
        "Delivery takes 2 to 4 working days across Morocco. Delivery is free above 500 MAD.",
        "Payment: cash on delivery or credit/debit card.",
        "Returns are accepted within 7 days if the product is unused and in its box.",
    ], embed=lambda text: embed_passages([text])[0])

    results = search_module.search("Do regular customers get rewards or points?")

    assert results[0][0].startswith("Question: loyalty program")


# ------------------------------------------------------------ /admin/saved-answers

@pytest.fixture
def saved(memory_db, fake_embeddings, model):
    """Two saved answers: 'loyalty program' (saved first) and 'gift wrapping'."""
    ids = []
    for topic, text in [(TOPIC, "Yes, 10% off after the third order."), ("gift wrapping", "Yes, free.")]:
        ledger_id = _ledger(memory_db, topic=topic)
        _inquiry(memory_db, ledger_id, _conversation(memory_db, *ASKED))
        model(reply("ok"))
        assert answer(ledger_id, text, save_to_knowledge=True).status_code == 200
        ids.append(ledger_id)
    memory_db.execute(
        "UPDATE document_chunks SET created_at = created_at - interval '1 day' "
        "WHERE unanswered_question_id = %s", (ids[0],),
    )
    return ids


def test_list_is_empty_on_an_empty_database(memory_db):
    response = client.get("/admin/saved-answers")
    assert response.status_code == 200
    assert response.json() == {"answers": []}


def test_list_most_recently_saved_first(saved):
    answers = client.get("/admin/saved-answers").json()["answers"]
    assert [(a["ledger_id"], a["question"], a["answer"]) for a in answers] == [
        (saved[1], "gift wrapping", "Yes, free."),
        (saved[0], TOPIC, "Yes, 10% off after the third order."),
    ]
    assert all(a["updated_at"] for a in answers)


def test_edit_replaces_the_text_and_re_embeds(memory_db, saved):
    before = memory_db.execute(
        "SELECT id, embedding FROM document_chunks WHERE unanswered_question_id = %s", (saved[0],)
    ).fetchone()

    response = client.put(f"/admin/saved-answers/{saved[0]}", json={"text": " Members save 15%. "})

    assert response.status_code == 200
    assert response.json()["answer"] == "Members save 15%."
    assert response.json()["question"] == TOPIC
    assert ledger_row(memory_db, saved[0]) == ("resolved", "Members save 15%.")
    after = memory_db.execute(
        "SELECT id, embedding, content FROM document_chunks WHERE unanswered_question_id = %s",
        (saved[0],),
    ).fetchone()
    assert after[0] == before[0]  # the same chunk, replaced in place
    assert not np.allclose(after[1].to_numpy(), before[1].to_numpy())
    assert np.allclose(after[1].to_numpy(), fake_embed("Question: loyalty program\nAnswer: Members save 15%."))
    assert after[2] == "Question: loyalty program\nAnswer: Members save 15%."
    assert len(saved_chunks(memory_db)) == 2
    # the edited answer is now the most recent
    assert client.get("/admin/saved-answers").json()["answers"][0]["ledger_id"] == saved[0]


@pytest.mark.parametrize(
    "ledger_key, payload, status, detail",
    [
        (0, {"text": ""}, 400, "the answer is empty"),
        (0, {"text": "  \n "}, 400, "the answer is empty"),
        (0, {"text": LONG}, 400, f"the limit for a saved answer is {saved_answers.MAX_LENGTH}"),
        (0, {}, 422, "invalid request: text: Field required"),
        (None, {"text": "ok"}, 404, "has no saved answer"),
        ("999", {"text": "ok"}, 404, "ledger question 999 does not exist"),
        ("abc", {"text": "ok"}, 404, "ledger question abc does not exist"),
    ],
)
def test_edit_errors_write_nothing(memory_db, saved, ledger_key, payload, status, detail):
    if ledger_key is None:  # a question without a saved answer
        ledger_key = _ledger(memory_db, topic="opening a shop in Rabat")
    elif ledger_key == 0:
        ledger_key = saved[0]
    before = snapshot(memory_db)

    response = client.put(f"/admin/saved-answers/{ledger_key}", json=payload)

    assert response.status_code == status
    assert detail in response.json()["detail"]
    assert snapshot(memory_db) == before


def test_remove_deletes_the_chunk_and_the_text(memory_db, saved):
    response = client.delete(f"/admin/saved-answers/{saved[0]}")

    assert response.status_code == 204
    assert ledger_row(memory_db, saved[0]) == ("reviewed", None)
    assert [c[0] for c in saved_chunks(memory_db)] == [saved[1]]
    found = [text for text, _ in search_module.search("loyalty program")]
    assert not any(text.startswith("Question: loyalty program") for text in found)
    # a second remove finds nothing to remove
    again = client.delete(f"/admin/saved-answers/{saved[0]}")
    assert again.status_code == 404
    assert again.json()["detail"] == f"ledger question {saved[0]} has no saved answer"


@pytest.mark.parametrize("bad", ["999", "0", "-1", "abc", str(2**63)])
def test_remove_unknown_is_404(memory_db, bad):
    response = client.delete(f"/admin/saved-answers/{bad}")
    assert response.status_code == 404
    assert response.json()["detail"] == f"ledger question {bad} does not exist"


def test_detail_shows_the_saved_text(saved):
    detail = client.get(f"/admin/inquiries/{saved[0]}").json()
    assert detail["status"] == "resolved"
    assert detail["approved_answer"] == "Yes, 10% off after the third order."


# ------------------------------------------- the Documents routes never see them

def test_documents_routes_ignore_saved_answers(memory_db, saved):
    document_id = document(memory_db, "faq", ["one part", "another part"])

    docs = client.get("/admin/documents").json()["documents"]
    assert [(d["id"], d["chunks"]) for d in docs] == [(document_id, 2)]
    assert client.get("/admin/stats").json()["documents"] == 1
    assert dashboard.list_documents()[0]["chunks"] == 2

    assert client.delete(f"/admin/documents/{document_id}").status_code == 204
    assert client.get("/admin/documents").json()["documents"] == []
    assert len(saved_chunks(memory_db)) == 2  # the saved answers are still there
    assert memory_db.execute(
        "SELECT count(*) FROM document_chunks WHERE document_id IS NOT NULL"
    ).fetchone() == (0,)


def test_deleting_an_unknown_document_does_not_touch_saved_answers(memory_db, saved):
    assert client.delete("/admin/documents/999").status_code == 404
    assert len(saved_chunks(memory_db)) == 2
