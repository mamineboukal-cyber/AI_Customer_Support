"""Admin answer path: an admin answers one ledger question (unanswered_questions) and
every conversation waiting on it (admin_inquiries, status 'waiting') gets a reply.

The model first writes the reply for every waiting conversation, outside any
transaction and without writing anything. Then one transaction marks the ledger row
and (with save_to_knowledge, see below) saves the answer as knowledge. Then, per
conversation, one transaction stores the raw admin answer (answered_at) and, when the
reply is usable, saves it as an assistant message and marks the inquiry delivered
(delivered_at). The status guard `WHERE status = 'waiting'` means an inquiry is never
answered or sent twice, even by two runs at once.

When the reply cannot be sent (model error, unusable reply, or the admin answer does
not cover the question) the inquiry stays 'answered', nothing is saved in the
conversation, and the result says why (also stored in delivery_error). Only 'waiting'
inquiries are picked up: requeue_undelivered() puts the undelivered ones back to
'waiting' so they can be answered again.

The ledger row goes to 'reviewed' (not 'resolved': that needs an approved answer). A
row that is already 'resolved' or 'ignored' is left as it is.

With save_to_knowledge the admin answer is also saved as knowledge for later customers
(app/services/saved_answers.py): approved_answer, status 'resolved' and one searchable
chunk. It is saved only when the model judged that it covers the question for at
least one waiting customer (a reply was written for them); otherwise saving is
skipped and the result says why (save_skipped_reason): every reply was "not covered",
or no reply could be written (model error, unusable reply), so coverage is unknown.
The decision uses the replies the model writes anyway: no extra model call. The save
runs in the same transaction as the ledger status change, BEFORE any reply is stored,
so a failed save (e.g. the embedding) writes nothing and sends nothing.

Sending the reply (WhatsApp) is not done here: answer_inquiry() returns the replies.
"""
import json
import re
from dataclasses import dataclass
from datetime import datetime

from app.core.db import connect
from app.core.llm_types import GenerateOptions
from app.core.plain_text import plain_text
from app.services import saved_answers
from app.services.conversations import HISTORY_LIMIT, get_history

REPLY_INSTRUCTION = """You write one message from MoroccoTech's customer support (an electronics store in Morocco) to a customer.
Earlier the customer asked something we could not answer, and we promised to come back. A store admin has now given the answer.

Write the reply:
- In the language the customer used in the conversation (English, French, Arabic or Darija, including Darija in Latin letters).
- Short and natural, continuing the conversation.
- Plain text only: no markdown (no ** for bold, no # headings).
- Use ONLY the information in the admin answer. Do not add any price, number, delay, condition, policy or other fact that is not in the admin answer. Do not guess.
- If the admin answer does not answer what the customer asked, set covered to false and leave reply empty.
"""

# a JSON reply: {"covered": true, "reply": "..."} (a plain JSON schema, converted by
# each provider adapter)
REPLY_CONFIG = GenerateOptions(
    system=REPLY_INSTRUCTION,
    json_schema={
        "type": "object",
        "properties": {
            "covered": {"type": "boolean"},
            "reply": {"type": "string"},
        },
        "required": ["covered", "reply"],
    },
)

_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


class AdminAnswerError(ValueError):
    """A bad request: nothing was written. `reason` says which kind, so callers
    (the HTTP routes) do not have to parse the message: empty, not_found,
    nothing_waiting, nothing_to_requeue or bad_transition."""

    def __init__(self, message, reason="invalid"):
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class WaitingInquiry:
    inquiry_id: int
    ledger_id: int
    topic: str
    frequency: int
    conversation_id: int
    created_at: datetime


class AnswerResults(list):
    """The Deliveries of one answer_inquiry() call (a list, as before), plus whether
    the answer was saved as knowledge and, when saving was asked but skipped, why."""

    def __init__(self, deliveries, saved_to_knowledge=False, save_skipped_reason=None):
        super().__init__(deliveries)
        self.saved_to_knowledge = saved_to_knowledge
        self.save_skipped_reason = save_skipped_reason


NOT_COVERED = "the admin answer does not cover the question"
# save_skipped_reason: why the answer was not saved (shown after "Not saved to the
# knowledge base: " in the dashboard)
SKIP_NOT_COVERED = "the admin answer does not cover the question (no customer's reply could use it)"
SKIP_UNKNOWN = (
    "no reply could be written, so it is not known whether the answer covers the "
    "question; retry the undelivered answers to save it"
)


@dataclass(frozen=True)
class Delivery:
    inquiry_id: int
    conversation_id: int
    status: str  # delivered | not_covered | failed | skipped
    reply: str | None = None
    error: str | None = None


def list_waiting():
    """Every waiting inquiry, oldest first."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT i.id, q.id, q.question, q.frequency, i.conversation_id, i.created_at "
            "FROM admin_inquiries i JOIN unanswered_questions q "
            "  ON q.id = i.unanswered_question_id "
            "WHERE i.status = 'waiting' ORDER BY i.created_at, i.id"
        ).fetchall()
    return [WaitingInquiry(*row) for row in rows]


def compose_reply(history, topic, admin_answer, write):
    """The reply text, or None when the admin answer does not cover the question.
    Raises when the model fails or its reply is unusable. `write(prompt, config)` is the
    model call, given by the caller (app/agent/admin_reply.py); it returns an LLMResponse."""
    conversation = "\n".join(
        f"{'customer' if role == 'user' else 'support'}: {text}" for role, text in history
    )
    prompt = (
        f"Conversation so far:\n{conversation}\n\n"
        f"Topic the customer asked about: {topic}\n\n"
        f"Admin answer: {admin_answer}\n\n"
        "Write the reply to the customer."
    )
    response = write(prompt, REPLY_CONFIG)
    try:
        data = json.loads(response.text or "")
    except json.JSONDecodeError as e:
        raise ValueError(f"the model did not return JSON: {response.text!r}") from e
    if not data.get("covered"):
        return None
    reply = plain_text((data.get("reply") or "").strip())
    if not reply:
        raise ValueError("the model returned an empty reply")
    added = set(_NUMBER.findall(reply)) - set(_NUMBER.findall(admin_answer))
    if added:
        raise ValueError(f"the reply adds numbers not in the admin answer: {sorted(added)}: {reply!r}")
    return reply


def _store(inquiry_id, conversation_id, admin_answer, reply, error=None):
    """One transaction. Returns False if the inquiry is no longer waiting.
    `error` is why an undelivered reply (reply None) was not sent (migration 0007)."""
    with connect() as conn:
        if reply is None:
            row = conn.execute(
                "UPDATE admin_inquiries SET status = 'answered', admin_answer = %s, "
                "answered_at = now(), delivery_error = %s "
                "WHERE id = %s AND status = 'waiting' RETURNING id",
                (admin_answer, error, inquiry_id),
            ).fetchone()
            return row is not None
        row = conn.execute(
            "UPDATE admin_inquiries SET status = 'delivered', admin_answer = %s, "
            "answered_at = now(), delivered_at = now() "
            "WHERE id = %s AND status = 'waiting' RETURNING id",
            (admin_answer, inquiry_id),
        ).fetchone()
        if row is None:
            return False
        conn.execute(
            # The admin's answer, delivered: an answer like any other (migration 0006).
            "INSERT INTO messages (conversation_id, role, content, reply_kind, by_admin) "
            "VALUES (%s, 'assistant', %s, 'normal', true)",
            (conversation_id, reply),
        )
        return True


def _compose(conversation_id, topic, admin_answer, write):
    """(reply, status, error) for one conversation; writes nothing. status is
    delivered (a usable reply), not_covered or failed."""
    try:
        history = get_history(conversation_id, HISTORY_LIMIT)
        reply = compose_reply(history, topic, admin_answer, write)
    except Exception as e:
        return None, "failed", str(e)
    if reply is None:
        return None, "not_covered", NOT_COVERED
    return reply, "delivered", None


def _deliver(inquiry_id, conversation_id, admin_answer, composed):
    reply, status, error = composed
    try:
        if not _store(inquiry_id, conversation_id, admin_answer, reply, error):
            return Delivery(inquiry_id, conversation_id, "skipped",
                            error="no longer waiting (handled by another run)")
        return Delivery(inquiry_id, conversation_id, status, reply, error)
    except Exception as e:  # a database error for this conversation only
        return Delivery(inquiry_id, conversation_id, "failed", error=str(e))


def _save_decision(composed):
    """(save, skipped_reason) from the composed replies: save when at least one reply
    was written (the model judged the answer covers that customer's question)."""
    statuses = {status for _, status, _ in composed}
    if "delivered" in statuses:
        return True, None
    if "not_covered" in statuses:
        return False, SKIP_NOT_COVERED
    return False, SKIP_UNKNOWN


def answer_inquiry(ledger_id, admin_answer, save_to_knowledge=False, *, write):
    """Answer ledger question `ledger_id` for every conversation waiting on it.
    Returns AnswerResults: one Delivery per conversation, plus saved_to_knowledge and
    save_skipped_reason. Raises AdminAnswerError, before writing anything or calling
    the model, for an empty answer, an unknown id, or no waiting inquiries, and with
    save_to_knowledge for an answer too long to save. See the module docstring for
    the order of the steps and when the answer is saved, and compose_reply for `write`."""
    if not (admin_answer or "").strip():
        raise AdminAnswerError("the admin answer is empty", "empty")
    to_save = None
    if save_to_knowledge:
        try:
            to_save = saved_answers.clean(admin_answer)
        except saved_answers.SavedAnswerError as e:
            raise AdminAnswerError(str(e), "invalid") from e
    with connect() as conn:
        row = conn.execute(
            "SELECT question FROM unanswered_questions WHERE id = %s", (ledger_id,)
        ).fetchone()
        if row is None:
            raise AdminAnswerError(f"ledger question {ledger_id} does not exist", "not_found")
        topic = row[0]
        waiting = conn.execute(
            "SELECT id, conversation_id FROM admin_inquiries "
            "WHERE unanswered_question_id = %s AND status = 'waiting' ORDER BY id",
            (ledger_id,),
        ).fetchall()
    if not waiting:
        raise AdminAnswerError(
            f"no waiting inquiries for ledger question {ledger_id}", "nothing_waiting"
        )

    # 1. every reply, nothing written yet
    composed = [_compose(c, topic, admin_answer, write) for _, c in waiting]

    # 2. one transaction: the ledger status and, if decided, the saved answer
    save, skipped_reason = _save_decision(composed) if to_save is not None else (False, None)
    with connect() as conn:
        conn.execute("SELECT 1 FROM unanswered_questions WHERE id = %s FOR UPDATE", (ledger_id,))
        conn.execute(
            "UPDATE unanswered_questions SET status = 'reviewed', reviewed_at = now() "
            "WHERE id = %s AND status IN ('pending', 'reviewed')",
            (ledger_id,),
        )
        if save:
            # same transaction: if saving fails, the status change above is undone too,
            # and no reply below is stored
            saved_answers.write(conn, ledger_id, topic, to_save)

    # 3. store (send) each reply
    deliveries = [
        _deliver(i, c, admin_answer, result) for (i, c), result in zip(waiting, composed, strict=False)
    ]
    return AnswerResults(deliveries, save, skipped_reason)


# --- dashboard: reading the ledger, ignoring a question, re-queueing failures ------

LEDGER_ID_MAX = 2**63 - 1  # unanswered_questions.id is a bigint

_QUESTION_COLUMNS = """
    q.id, q.question, q.status, q.frequency,
    count(i.id) FILTER (WHERE i.status = 'waiting') AS waiting,
    q.created_at AS first_asked,
    greatest(q.created_at, max(i.created_at)) AS last_asked
"""


def _question(row):
    keys = ("id", "topic", "status", "frequency", "waiting", "first_asked", "last_asked")
    return dict(zip(keys, row, strict=False))


def list_questions(include_all=False):
    """One entry per ledger question: those with at least one waiting conversation
    (an ignored question never: the admin decided not to answer it), or every one with
    include_all. Most waiting conversations first, then the question whose earliest
    waiting customer has waited longest.

    first_asked is when the ledger row was created (the first customer); last_asked is
    the newest inquiry. A customer who asks an ignored question gets no inquiry (see
    record_inquiry), so they do not move last_asked."""
    with connect() as conn:
        rows = conn.execute(
            f"SELECT {_QUESTION_COLUMNS} "
            "FROM unanswered_questions q "
            "LEFT JOIN admin_inquiries i ON i.unanswered_question_id = q.id "
            "GROUP BY q.id "
            "HAVING %(all)s OR (q.status <> 'ignored' "
            "                   AND count(i.id) FILTER (WHERE i.status = 'waiting') > 0) "
            "ORDER BY waiting DESC, "
            "  coalesce(min(i.created_at) FILTER (WHERE i.status = 'waiting'), q.created_at), "
            "  q.id",
            {"all": include_all},
        ).fetchall()
    return [_question(row) for row in rows]


# Messages shown around the one that raised an inquiry, on each side.
INQUIRY_CONTEXT = 3


def _inquiry_window(conn, conversation_id, created_at, message_id=None):
    """The customer message that raised the inquiry, with up to INQUIRY_CONTEXT messages
    before and after it, oldest first. Returns (messages, trigger_method).

    "link": message_id is set and that message still exists in the conversation; the
    window is built around it. "time": otherwise. chat_turn records the inquiry BEFORE it
    saves the turn's messages, so the trigger is the first customer message saved at or
    after created_at. (If there is none, the latest one before it.) Without any customer
    message: the last HISTORY_LIMIT messages, none marked."""
    rows = conn.execute(
        "WITH ordered AS ("
        "  SELECT id, role, content, created_at, reply_kind, by_admin,"
        "         row_number() OVER (ORDER BY id) AS n"
        "  FROM messages WHERE conversation_id = %(c)s"
        "), linked AS ("
        "  SELECT n FROM ordered WHERE id = %(m)s"
        "), trigger AS ("
        "  SELECT coalesce("
        "    (SELECT n FROM linked),"
        "    (SELECT n FROM ordered WHERE role = 'user' AND created_at >= %(t)s ORDER BY n LIMIT 1),"
        "    (SELECT n FROM ordered WHERE role = 'user' AND created_at < %(t)s ORDER BY n DESC LIMIT 1)"
        "  ) AS n, EXISTS (SELECT 1 FROM linked) AS is_link"
        ") "
        "SELECT o.id, o.role, o.content, o.created_at, o.reply_kind, o.by_admin, o.n = t.n,"
        "       t.is_link "
        "FROM ordered o, trigger t "
        "WHERE CASE WHEN t.n IS NULL THEN o.n > (SELECT max(n) FROM ordered) - %(last)s "
        "           ELSE o.n BETWEEN t.n - %(ctx)s AND t.n + %(ctx)s END "
        "ORDER BY o.n",
        {"c": conversation_id, "t": created_at, "m": message_id,
         "last": HISTORY_LIMIT, "ctx": INQUIRY_CONTEXT},
    ).fetchall()
    method = "link" if rows and rows[0][7] else "time"
    return [
        {"id": mid, "role": role, "text": text, "created_at": at, "reply_kind": kind,
         "by_admin": by_admin, "triggered_inquiry": bool(hit)}
        for mid, role, text, at, kind, by_admin, hit, _ in rows
    ], method


def question_detail(ledger_id):
    """The ledger question and every inquiry under it (waiting, answered, delivered),
    each with the last messages of its conversation. None for an unknown id."""
    if not 0 < ledger_id <= LEDGER_ID_MAX:
        return None
    with connect() as conn:
        row = conn.execute(
            f"SELECT {_QUESTION_COLUMNS}, q.approved_answer, q.reviewed_at "
            "FROM unanswered_questions q "
            "LEFT JOIN admin_inquiries i ON i.unanswered_question_id = q.id "
            "WHERE q.id = %s GROUP BY q.id",
            (ledger_id,),
        ).fetchone()
        if row is None:
            return None
        rows = conn.execute(
            "SELECT i.id, i.conversation_id, c.visitor_id, i.status, i.created_at, "
            "       i.admin_answer, i.answered_at, i.delivered_at, i.delivery_error, i.message_id "
            "FROM admin_inquiries i JOIN conversations c ON c.id = i.conversation_id "
            "WHERE i.unanswered_question_id = %s ORDER BY i.created_at, i.id",
            (ledger_id,),
        ).fetchall()
        windows = {r[0]: _inquiry_window(conn, r[1], r[4], r[9]) for r in rows}
    detail = _question(row[:7])
    detail["approved_answer"], detail["reviewed_at"] = row[7], row[8]
    detail["inquiries"] = []
    for (inquiry_id, conversation_id, visitor_id, status, created_at,
         admin_answer, answered_at, delivered_at, delivery_error, _message_id) in rows:
        if status == "waiting":
            delivered, reason = None, None
        elif status == "delivered":
            delivered, reason = True, None
        else:  # answered: the reply was not sent
            delivered = False
            reason = delivery_error or "not recorded (answered before reasons were stored)"
        detail["inquiries"].append({
            "inquiry_id": inquiry_id,
            "conversation_id": conversation_id,
            "visitor_id": visitor_id,
            "status": status,
            "created_at": created_at,
            "admin_answer": admin_answer,
            "answered_at": answered_at,
            "delivered_at": delivered_at,
            "delivered": delivered,
            "not_delivered_reason": reason,
            # the message that raised the inquiry and its neighbours, not the latest ones
            "trigger_method": windows[inquiry_id][1],
            "messages": windows[inquiry_id][0],
        })
    return detail


# The only status changes the dashboard may make: ignore a question that is still open,
# or bring an ignored one back. 'reviewed' is set by answer_inquiry, 'resolved' (with an
# approved answer) by the weekly review.
TRANSITIONS = {"ignored": ("pending", "reviewed"), "pending": ("ignored",)}


def set_question_status(ledger_id, status):
    """Ignore a ledger question or bring it back to pending. Setting the status it
    already has changes nothing. Returns the question (list_questions shape).
    Does not touch its inquiries: see record_inquiry for what 'ignored' means."""
    if status not in TRANSITIONS:
        raise AdminAnswerError(f"status must be one of: {', '.join(TRANSITIONS)}", "invalid")
    if not 0 < ledger_id <= LEDGER_ID_MAX:
        raise AdminAnswerError(f"ledger question {ledger_id} does not exist", "not_found")
    with connect() as conn:
        row = conn.execute(
            "SELECT status FROM unanswered_questions WHERE id = %s FOR UPDATE", (ledger_id,)
        ).fetchone()
        if row is None:
            raise AdminAnswerError(f"ledger question {ledger_id} does not exist", "not_found")
        current = row[0]
        if current != status:
            if current not in TRANSITIONS[status]:
                raise AdminAnswerError(
                    f"ledger question {ledger_id} is {current}: it cannot become {status}",
                    "bad_transition",
                )
            conn.execute(
                "UPDATE unanswered_questions SET status = %s, "
                "reviewed_at = CASE WHEN %s = 'ignored' THEN now() ELSE reviewed_at END "
                "WHERE id = %s",
                (status, status, ledger_id),
            )
        result = conn.execute(
            f"SELECT {_QUESTION_COLUMNS} FROM unanswered_questions q "
            "LEFT JOIN admin_inquiries i ON i.unanswered_question_id = q.id "
            "WHERE q.id = %s GROUP BY q.id",
            (ledger_id,),
        ).fetchone()
    return _question(result)


def requeue_undelivered(ledger_id):
    """Put this question's answered-but-not-delivered inquiries back to 'waiting', so
    the next answer_inquiry() picks them up again (with the same or a better answer).
    Delivered inquiries are never touched, so nothing can be sent twice.
    Returns the re-queued inquiry ids."""
    if not 0 < ledger_id <= LEDGER_ID_MAX:
        raise AdminAnswerError(f"ledger question {ledger_id} does not exist", "not_found")
    with connect() as conn:
        if conn.execute(
            "SELECT 1 FROM unanswered_questions WHERE id = %s FOR UPDATE", (ledger_id,)
        ).fetchone() is None:
            raise AdminAnswerError(f"ledger question {ledger_id} does not exist", "not_found")
        rows = conn.execute(
            "UPDATE admin_inquiries SET status = 'waiting', admin_answer = NULL, "
            "answered_at = NULL, delivery_error = NULL "
            "WHERE unanswered_question_id = %s AND status = 'answered' RETURNING id",
            (ledger_id,),
        ).fetchall()
        if not rows:
            raise AdminAnswerError(
                f"no undelivered answers to retry for ledger question {ledger_id}",
                "nothing_to_requeue",
            )
    return sorted(r[0] for r in rows)
