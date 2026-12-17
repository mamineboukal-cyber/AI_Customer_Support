"""/admin/inquiries routes against the throwaway test DB (conftest.py). The model is
scripted (the `model` fixture of test_admin_answers.py): no Gemini call."""
import threading
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.inquiries import record_inquiry

# Shared with the CLI tests: the same data helpers and the same scripted model.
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
UTC = UTC
T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def ledger(db, topic, created_at, status="pending", frequency=1, approved=None):
    ledger_id = _ledger(db, topic=topic, status=status, frequency=frequency, approved=approved)
    db.execute("UPDATE unanswered_questions SET created_at = %s WHERE id = %s", (created_at, ledger_id))
    return ledger_id


def inquiry(db, ledger_id, created_at, status="waiting", conversation=None):
    inquiry_id = _inquiry(db, ledger_id, conversation or _conversation(db, *ASKED), status)
    db.execute("UPDATE admin_inquiries SET created_at = %s WHERE id = %s", (created_at, inquiry_id))
    return inquiry_id


def snapshot(db):
    return [
        db.execute(f"SELECT * FROM {t} ORDER BY id").fetchall()
        for t in ("unanswered_questions", "admin_inquiries", "messages")
    ]


def assistant_messages(db, conversation_id):
    return [r[0] for r in db.execute(
        "SELECT content FROM messages WHERE conversation_id = %s AND role = 'assistant' "
        "ORDER BY id", (conversation_id,)
    )]


def when(value):
    return datetime.fromisoformat(value)


# ---------------------------------------------------------------- GET /admin/inquiries

@pytest.mark.parametrize("query", ["", "?status=waiting", "?status=all"])
def test_list_on_an_empty_database(memory_db, query):
    response = client.get(f"/admin/inquiries{query}")

    assert response.status_code == 200
    assert response.json()["questions"] == []


@pytest.fixture
def ledger_data(memory_db):
    """A: 2 waiting since T0+1h; E: 2 waiting since T0+2h; B: 1 waiting + 1 delivered;
    C: answered only; D: ignored, no inquiries."""
    db = memory_db
    ids = {}
    ids["A"] = ledger(db, "loyalty program", T0, frequency=2)
    inquiry(db, ids["A"], T0 + timedelta(hours=1))
    inquiry(db, ids["A"], T0 + timedelta(hours=5))
    ids["E"] = ledger(db, "store in rabat", T0 - timedelta(days=1), frequency=2)
    inquiry(db, ids["E"], T0 + timedelta(hours=2))
    inquiry(db, ids["E"], T0 + timedelta(hours=3))
    ids["B"] = ledger(db, "x1 battery life", T0 - timedelta(days=3), status="reviewed", frequency=2)
    inquiry(db, ids["B"], T0 - timedelta(days=3), status="delivered")
    inquiry(db, ids["B"], T0 + timedelta(hours=8))
    ids["C"] = ledger(db, "gift cards", T0 - timedelta(days=5), status="reviewed")
    inquiry(db, ids["C"], T0 - timedelta(days=5), status="answered")
    ids["D"] = ledger(db, "bitcoin", T0 - timedelta(days=9), status="ignored")
    return ids


def test_list_waiting_is_most_urgent_first(ledger_data):
    ids = ledger_data

    questions = client.get("/admin/inquiries").json()["questions"]

    # A and E both have 2 waiting: A's earliest waiting customer (T0+1h) waited longer
    # than E's (T0+2h), although E's ledger row is older. Then B; C and D have none.
    assert [(q["id"], q["waiting"]) for q in questions] == [
        (ids["A"], 2), (ids["E"], 2), (ids["B"], 1),
    ]
    a = questions[0]
    assert (a["topic"], a["status"], a["frequency"]) == ("loyalty program", "pending", 2)
    assert when(a["first_asked"]) == T0
    assert when(a["last_asked"]) == T0 + timedelta(hours=5)


def test_list_all_adds_questions_with_nobody_waiting(ledger_data):
    ids = ledger_data

    questions = client.get("/admin/inquiries?status=all").json()["questions"]

    # Nobody waiting on C and D: the older question (D, 9 days) comes first.
    assert [q["id"] for q in questions] == [ids["A"], ids["E"], ids["B"], ids["D"], ids["C"]]
    d = questions[3]
    assert (d["status"], d["waiting"]) == ("ignored", 0)
    assert when(d["last_asked"]) == when(d["first_asked"]) == T0 - timedelta(days=9)


@pytest.mark.parametrize("status", ["pending", "ALL", ""])
def test_list_rejects_an_unknown_status(memory_db, status):
    response = client.get(f"/admin/inquiries?status={status}")

    assert response.status_code == 400
    assert response.json() == {"detail": "status must be waiting or all"}


# ---------------------------------------------------------------- GET /admin/inquiries/{id}

@pytest.mark.parametrize("bad", ["999", "0", "abc", "-1", "9" * 30, "１"])
def test_detail_of_an_unknown_id_is_404(memory_db, bad):
    response = client.get(f"/admin/inquiries/{bad}")

    assert response.status_code == 404
    assert response.json() == {"detail": f"ledger question {bad} does not exist"}


def test_detail_lists_every_inquiry_with_its_conversation(memory_db):
    db = memory_db
    ledger_id = ledger(db, "loyalty program", T0, status="reviewed", frequency=3)
    long_chat = _conversation(db, *[("user" if i % 2 == 0 else "assistant", f"m{i}") for i in range(8)])
    visitor = db.execute("INSERT INTO visitors DEFAULT VALUES RETURNING id").fetchone()[0]
    db.execute("UPDATE conversations SET visitor_id = %s WHERE id = %s", (visitor, long_chat))
    # m0 and m1 were saved before the inquiry, m2 right after it: m2 raised it.
    for i, (message_id,) in enumerate(db.execute(
            "SELECT id FROM messages WHERE conversation_id = %s ORDER BY id", (long_chat,)).fetchall()):
        db.execute("UPDATE messages SET created_at = %s WHERE id = %s",
                   (T0 + timedelta(hours=3, minutes=i, seconds=-90), message_id))
    waiting = inquiry(db, ledger_id, T0 + timedelta(hours=3), conversation=long_chat)
    delivered = inquiry(db, ledger_id, T0 + timedelta(hours=1), status="delivered")
    failed = inquiry(db, ledger_id, T0 + timedelta(hours=2), status="answered")
    db.execute(
        "UPDATE admin_inquiries SET delivery_error = 'the model returned an empty reply' "
        "WHERE id = %s", (failed,)
    )

    body = client.get(f"/admin/inquiries/{ledger_id}").json()

    assert (body["id"], body["topic"], body["status"], body["frequency"], body["waiting"]) == (
        ledger_id, "loyalty program", "reviewed", 3, 1)
    assert [i["inquiry_id"] for i in body["inquiries"]] == [delivered, failed, waiting]  # oldest first
    d, f, w = body["inquiries"]
    assert (d["status"], d["delivered"], d["not_delivered_reason"]) == ("delivered", True, None)
    assert (f["status"], f["delivered"], f["not_delivered_reason"]) == (
        "answered", False, "the model returned an empty reply")
    assert f["admin_answer"] == "old"
    assert (w["status"], w["delivered"], w["not_delivered_reason"]) == ("waiting", None, None)
    assert (w["conversation_id"], w["visitor_id"]) == (long_chat, str(visitor))
    assert d["visitor_id"] is None
    # The message that raised it (m2) and up to 3 on each side: m0..m5, not the last 6.
    assert [(m["role"], m["text"], m["triggered_inquiry"]) for m in w["messages"]] == [
        ("user" if i % 2 == 0 else "assistant", f"m{i}", i == 2) for i in range(0, 6)
    ]
    assert [(m["role"], m["text"]) for m in d["messages"]] == list(ASKED)


def test_detail_of_an_old_failure_without_a_stored_reason(memory_db):
    ledger_id = ledger(memory_db, "gift cards", T0)
    inquiry(memory_db, ledger_id, T0, status="answered")

    [only] = client.get(f"/admin/inquiries/{ledger_id}").json()["inquiries"]

    assert only["not_delivered_reason"] == "not recorded (answered before reasons were stored)"


# ---------------------------------------------------------------- POST .../answer

@pytest.fixture
def waiting2(memory_db):
    db = memory_db
    ledger_id = ledger(db, "loyalty program", T0, frequency=2)
    a, b = _conversation(db, *ASKED), _conversation(db, *ASKED)
    ia, ib = inquiry(db, ledger_id, T0, conversation=a), inquiry(db, ledger_id, T0, conversation=b)
    return dict(db=db, ledger=ledger_id, a=a, b=b, ia=ia, ib=ib)


def post_answer(ledger_id, text=ADMIN_ANSWER, http=client):
    return http.post(f"/admin/inquiries/{ledger_id}/answer", json={"text": text})


def test_answer_delivers_to_everyone_waiting(waiting2, model):
    t = waiting2
    calls = model(reply("Yes, 10% off after your third order."), reply("Oui, 10% après la troisième commande."))

    response = post_answer(t["ledger"])

    assert response.status_code == 200
    body = response.json()
    assert (body["ledger_id"], body["delivered"], body["total"]) == (t["ledger"], 2, 2)
    assert [(r["inquiry_id"], r["status"], r["delivered"], r["reason"]) for r in body["results"]] == [
        (t["ia"], "delivered", True, None), (t["ib"], "delivered", True, None),
    ]
    assert assistant_messages(t["db"], t["a"])[-1] == "Yes, 10% off after your third order."
    assert assistant_messages(t["db"], t["b"])[-1] == "Oui, 10% après la troisième commande."
    assert len(calls) == 2
    assert t["db"].execute(
        "SELECT status FROM unanswered_questions WHERE id = %s", (t["ledger"],)
    ).fetchone() == ("reviewed",)


def test_one_model_failure_is_that_conversations_result_not_a_500(waiting2, model):
    t = waiting2
    model(RuntimeError("Gemini 429 RESOURCE_EXHAUSTED"), reply("Yes, 10% off."))

    response = post_answer(t["ledger"])

    assert response.status_code == 200
    first, second = response.json()["results"]
    assert (first["status"], first["delivered"], first["reply"]) == ("failed", False, None)
    assert first["reason"] == "Gemini 429 RESOURCE_EXHAUSTED"
    assert (second["status"], second["delivered"]) == ("delivered", True)
    assert assistant_messages(t["db"], t["a"]) == [ASKED[1][1]]  # nothing sent to a
    # The reason is kept for the detail view.
    detail = client.get(f"/admin/inquiries/{t['ledger']}").json()["inquiries"]
    assert detail[0]["not_delivered_reason"] == "Gemini 429 RESOURCE_EXHAUSTED"


def test_number_guard_refuses_a_reply_with_a_new_number(waiting2, model):
    t = waiting2
    model(reply("Yes, 15% off after 3 orders."), reply("Yes, 10% off."))

    first, second = post_answer(t["ledger"]).json()["results"]

    assert first["status"] == "failed"
    assert first["reason"].startswith("the reply adds numbers not in the admin answer: ['15', '3']")
    assert second["status"] == "delivered"
    assert assistant_messages(t["db"], t["a"]) == [ASKED[1][1]]


def test_mixed_results(memory_db, model):
    db = memory_db
    ledger_id = ledger(db, "loyalty program", T0, frequency=3)
    convs = [_conversation(db, *ASKED) for _ in range(3)]
    for c in convs:
        inquiry(db, ledger_id, T0, conversation=c)
    model(reply("Yes, 10% off."), reply("", covered=False), "not json")

    body = post_answer(ledger_id).json()

    assert [(r["status"], r["delivered"]) for r in body["results"]] == [
        ("delivered", True), ("not_covered", False), ("failed", False),
    ]
    assert body["results"][1]["reason"] == "the admin answer does not cover the question"
    assert body["results"][2]["reason"].startswith("the model did not return JSON")
    assert (body["delivered"], body["total"]) == (1, 3)


@pytest.mark.parametrize(
    "ledger_key, payload, status, detail",
    [
        ("real", {"text": ""}, 400, "the admin answer is empty"),
        ("real", {"text": "  \n "}, 400, "the admin answer is empty"),
        ("real", {}, 422, "invalid request: text: Field required"),
        ("real", {"text": 5}, 422, "invalid request: text: Input should be a valid string"),
        ("unknown", {"text": ADMIN_ANSWER}, 404, "ledger question {id} does not exist"),
        ("abc", {"text": ADMIN_ANSWER}, 404, "ledger question abc does not exist"),
        ("nobody", {"text": ADMIN_ANSWER}, 409, "no waiting inquiries for ledger question {id}"),
    ],
)
def test_answer_validation_writes_nothing(waiting2, model, ledger_key, payload, status, detail):
    t = waiting2
    nobody = ledger(t["db"], "gift cards", T0)
    target = {"real": t["ledger"], "unknown": 999999, "abc": "abc", "nobody": nobody}[ledger_key]
    calls = model()
    before = snapshot(t["db"])

    response = client.post(f"/admin/inquiries/{target}/answer", json=payload)

    assert response.status_code == status
    assert response.json() == {"detail": detail.format(id=target)}
    assert snapshot(t["db"]) == before
    assert calls == []


def test_answering_twice_does_not_send_twice(waiting2, model):
    t = waiting2
    calls = model(reply("Yes, 10% off."), reply("Yes, 10% off."))
    assert post_answer(t["ledger"]).status_code == 200
    after_first = snapshot(t["db"])

    again = post_answer(t["ledger"])

    assert again.status_code == 409
    assert again.json() == {"detail": f"no waiting inquiries for ledger question {t['ledger']}"}
    assert snapshot(t["db"]) == after_first
    assert len(calls) == 2  # no model call for the second POST


def test_two_posts_at_the_same_time_send_once(memory_db, model):
    db = memory_db
    ledger_id = ledger(db, "loyalty program", T0)
    conv = _conversation(db, *ASKED)
    inquiry(db, ledger_id, T0, conversation=conv)
    both_composing = threading.Barrier(2, timeout=30)

    def slow_reply():
        both_composing.wait()  # both requests have read the inquiry as waiting
        return reply("Yes, 10% off.")

    model(slow_reply, slow_reply)
    bodies = []

    def run():
        bodies.append(post_answer(ledger_id, http=TestClient(app)).json())

    threads = [threading.Thread(target=run) for _ in range(2)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()

    statuses = sorted(r["status"] for body in bodies for r in body["results"])
    assert statuses == ["delivered", "skipped"]
    assert assistant_messages(db, conv) == [ASKED[1][1], "Yes, 10% off."]


# ---------------------------------------------------------------- PATCH (ignore / bring back)

def patch(ledger_id, status):
    return client.patch(f"/admin/inquiries/{ledger_id}", json={"status": status})


def ledger_status(db, ledger_id):
    return db.execute(
        "SELECT status, reviewed_at IS NOT NULL FROM unanswered_questions WHERE id = %s", (ledger_id,)
    ).fetchone()


@pytest.mark.parametrize("start", ["pending", "reviewed"])
def test_ignore_an_open_question(memory_db, start):
    ledger_id = ledger(memory_db, "bitcoin", T0, status=start)

    response = patch(ledger_id, "ignored")

    assert response.status_code == 200
    assert (response.json()["id"], response.json()["status"]) == (ledger_id, "ignored")
    assert ledger_status(memory_db, ledger_id) == ("ignored", True)


def test_bring_an_ignored_question_back(memory_db):
    ledger_id = ledger(memory_db, "bitcoin", T0, status="ignored")

    response = patch(ledger_id, "pending")

    assert response.status_code == 200
    assert response.json()["status"] == "pending"
    assert ledger_status(memory_db, ledger_id)[0] == "pending"


@pytest.mark.parametrize("status", ["ignored", "pending"])
def test_setting_the_same_status_changes_nothing(memory_db, status):
    ledger_id = ledger(memory_db, "bitcoin", T0, status=status)
    before = snapshot(memory_db)

    assert patch(ledger_id, status).status_code == 200
    assert snapshot(memory_db) == before


@pytest.mark.parametrize(
    "start, target",
    [("resolved", "ignored"), ("resolved", "pending"), ("reviewed", "pending")],
)
def test_other_transitions_are_refused(memory_db, start, target):
    ledger_id = ledger(memory_db, "bitcoin", T0, status=start,
                       approved="Approved." if start == "resolved" else None)
    before = snapshot(memory_db)

    response = patch(ledger_id, target)

    assert response.status_code == 409
    assert response.json() == {"detail": f"ledger question {ledger_id} is {start}: it cannot become {target}"}
    assert snapshot(memory_db) == before


@pytest.mark.parametrize(
    "payload, status, detail",
    [
        ({"status": "resolved"}, 400, "status must be one of: ignored, pending"),
        ({"status": "reviewed"}, 400, "status must be one of: ignored, pending"),
        ({}, 422, "invalid request: status: Field required"),
    ],
)
def test_patch_validation(memory_db, payload, status, detail):
    ledger_id = ledger(memory_db, "bitcoin", T0)

    response = client.patch(f"/admin/inquiries/{ledger_id}", json=payload)

    assert (response.status_code, response.json()) == (status, {"detail": detail})


def test_patch_unknown_id_is_404(memory_db):
    assert patch(999999, "ignored").json() == {"detail": "ledger question 999999 does not exist"}
    assert patch("abc", "ignored").status_code == 404


def test_ignoring_keeps_waiting_inquiries_and_stops_new_ones(memory_db, model):
    """The existing behaviour (record_inquiry, answer_inquiry), unchanged."""
    db = memory_db
    ledger_id = ledger(db, "loyalty program", T0, frequency=1)
    already = _conversation(db, *ASKED)
    inquiry(db, ledger_id, T0, conversation=already)
    patch(ledger_id, "ignored")

    # The conversation already waiting stays waiting, and can still be answered; the
    # question just no longer shows among those that need attention.
    assert client.get("/admin/inquiries").json()["questions"] == []
    assert client.get("/admin/inquiries?status=all").json()["questions"][0]["waiting"] == 1
    # A new customer asking the same thing: no inquiry, no frequency (the bot hands off).
    newcomer = _conversation(db, ("user", "loyalty program?"))
    assert record_inquiry(newcomer, "Loyalty program") is False
    assert db.execute(
        "SELECT count(*) FROM admin_inquiries WHERE conversation_id = %s", (newcomer,)
    ).fetchone() == (0,)
    model(reply("Yes, 10% off."))
    assert post_answer(ledger_id).json()["delivered"] == 1
    assert ledger_status(db, ledger_id)[0] == "ignored"  # answering does not un-ignore

    # Brought back: new customers get an inquiry again.
    patch(ledger_id, "pending")
    assert record_inquiry(newcomer, "Loyalty program") is True
    assert db.execute(
        "SELECT frequency FROM unanswered_questions WHERE id = %s", (ledger_id,)
    ).fetchone() == (2,)


# ---------------------------------------------------------------- POST .../requeue (retry)

def test_retry_after_a_failure_then_answer_again(waiting2, model):
    t = waiting2
    model(RuntimeError("Gemini 503"), reply("Yes, 10% off."))
    post_answer(t["ledger"])

    response = client.post(f"/admin/inquiries/{t['ledger']}/requeue")

    assert response.status_code == 200
    assert response.json() == {"ledger_id": t["ledger"], "requeued": [t["ia"]]}
    rows = dict(t["db"].execute(
        "SELECT id, (status, admin_answer, answered_at, delivery_error) FROM admin_inquiries"
    ).fetchall())
    assert rows[t["ia"]] == ("waiting", None, None, None)
    assert rows[t["ib"]][0] == "delivered"  # untouched

    model(reply("Yes, 10% off."))
    body = post_answer(t["ledger"]).json()
    assert [(r["inquiry_id"], r["status"]) for r in body["results"]] == [(t["ia"], "delivered")]
    assert assistant_messages(t["db"], t["b"]) == [ASKED[1][1], "Yes, 10% off."]  # b: once


def test_retry_with_nothing_to_retry_is_409(waiting2, model):
    t = waiting2
    model(reply("Yes, 10% off."), reply("Yes, 10% off."))
    post_answer(t["ledger"])
    before = snapshot(t["db"])

    response = client.post(f"/admin/inquiries/{t['ledger']}/requeue")

    assert response.status_code == 409
    assert response.json() == {"detail": f"no undelivered answers to retry for ledger question {t['ledger']}"}
    assert snapshot(t["db"]) == before


def test_retry_unknown_id_is_404(memory_db):
    assert client.post("/admin/inquiries/999999/requeue").status_code == 404
    assert client.post("/admin/inquiries/abc/requeue").status_code == 404


def test_an_ignored_question_is_not_listed_as_waiting(memory_db):
    db = memory_db
    kept = ledger(db, "loyalty program", T0)
    inquiry(db, kept, T0 + timedelta(hours=1))
    ignored = ledger(db, "store in rabat", T0, status="ignored")
    inquiry(db, ignored, T0 + timedelta(hours=2))

    waiting = client.get("/admin/inquiries").json()["questions"]
    everything = client.get("/admin/inquiries?status=all").json()["questions"]

    assert [q["id"] for q in waiting] == [kept]
    # still there with "all", and its customer still counted on the question itself
    assert {q["id"]: (q["status"], q["waiting"]) for q in everything}[ignored] == ("ignored", 1)
