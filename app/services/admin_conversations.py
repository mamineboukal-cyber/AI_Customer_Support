"""Database reads behind GET /admin/visitors and GET /admin/conversations (app/api/admin),
and the two writes of the human handoff: the team's message and return-to-bot.

Every `mode` shown here is the EFFECTIVE mode, as on the customer side
(app.services.handoff.effective_mode): a waiting_human or human conversation whose time has
run out counts as "bot", and a non-bot mode without mode_updated_at counts as run out.
"""
import uuid

from app.core.db import connect
from app.retrieval.sources import sources_by_message
from app.services.conversations import rating_name
from app.services.handoff import (
    HUMAN_SILENCE_RESUME,
    WAITING_HUMAN_RESUME,
    effective_mode,
    lock_mode,
)

PREVIEW_CHARS = 100
CONVERSATION_ID_MAX = 2**63 - 1  # conversations.id is a bigint
MESSAGE_MAX_CHARS = 2000  # same limit as the customer's message (ChatRequest in app/api/chat.py)
ANONYMOUS = "null"  # the path word for conversations without a visitor

# SQL twin of handoff.effective_mode for the columns of conversations `c`. Named
# parameters: the durations come from handoff.py, never copied here.
_EFFECTIVE_MODE = """
    CASE WHEN c.mode = 'bot' OR c.mode_updated_at IS NULL THEN 'bot'
         WHEN now() - c.mode_updated_at >
              CASE c.mode WHEN 'waiting_human' THEN %(waiting_resume)s
                          ELSE %(human_resume)s END THEN 'bot'
         ELSE c.mode END
"""
_MODE_PARAMS = {"waiting_resume": WAITING_HUMAN_RESUME, "human_resume": HUMAN_SILENCE_RESUME}

# One row per conversation with its message statistics. Aggregating per conversation
# first keeps the visitor totals right (no join fan-out between conversations and messages).
_PER_CONVERSATION = """
    SELECT c.id, c.session_id, c.visitor_id, c.started_at AS created_at,
           {mode} AS mode,
           count(m.id) AS messages,
           min(m.created_at) AS first_message,
           max(m.created_at) AS last_message,
           count(*) FILTER (WHERE m.role = 'assistant' AND m.reply_kind = 'handoff') AS handoffs,
           count(*) FILTER (WHERE m.role = 'assistant' AND m.reply_kind = 'inquiry') AS inquiries
    FROM conversations c LEFT JOIN messages m ON m.conversation_id = c.id
    GROUP BY c.id
""".replace("{mode}", _EFFECTIVE_MODE)


def parse_visitor_id(raw: str):
    """A uuid.UUID, ANONYMOUS, or None when the text cannot be a visitor id."""
    if raw == ANONYMOUS:
        return ANONYMOUS
    if len(raw) != 36:  # uuid.UUID() also accepts braces, urn: prefixes and no hyphens
        return None
    try:
        return uuid.UUID(raw)
    except ValueError:
        return None


def list_visitors(limit: int, offset: int) -> dict:
    """One entry per visitor, most recently active first; conversations without a
    visitor are one entry whose id is None. A visitor with no conversation yet is
    listed too (activity = when the visitor was created)."""
    with connect() as conn:
        rows = conn.execute(
            f"""
            WITH conv AS ({_PER_CONVERSATION}), per_visitor AS (
                SELECT visitor_id,
                       count(*) AS conversations,
                       sum(messages)::bigint AS messages,
                       min(coalesce(first_message, created_at)) AS first_activity,
                       max(coalesce(last_message, created_at)) AS last_activity,
                       sum(handoffs)::bigint AS handoffs,
                       sum(inquiries)::bigint AS inquiries
                FROM conv GROUP BY visitor_id
                UNION ALL
                SELECT v.id, 0, 0, v.created_at, v.created_at, 0, 0
                FROM visitors v
                WHERE NOT EXISTS (SELECT 1 FROM conv WHERE conv.visitor_id = v.id)
            )
            SELECT * FROM per_visitor
            ORDER BY last_activity DESC, visitor_id::text NULLS LAST
            LIMIT %(limit)s OFFSET %(offset)s
            """,
            {**_MODE_PARAMS, "limit": limit, "offset": offset},
        ).fetchall()
        total = conn.execute(
            "SELECT (SELECT count(*) FROM visitors) "
            "     + (CASE WHEN EXISTS (SELECT 1 FROM conversations WHERE visitor_id IS NULL) "
            "             THEN 1 ELSE 0 END)"
        ).fetchone()[0]
    keys = ("id", "conversations", "messages", "first_activity", "last_activity",
            "handoffs", "inquiries")
    visitors = []
    for row in rows:
        entry = dict(zip(keys, row, strict=False))
        entry["id"] = str(entry["id"]) if entry["id"] is not None else None
        visitors.append(entry)
    return {"total": total, "limit": limit, "offset": offset, "visitors": visitors}


def visitor_conversations(visitor):
    """The conversations of one visitor (a uuid.UUID, or ANONYMOUS), newest first.
    None when that visitor does not exist; ANONYMOUS always exists (maybe empty)."""
    anonymous = visitor == ANONYMOUS
    with connect() as conn:
        if not anonymous:
            known = conn.execute("SELECT 1 FROM visitors WHERE id = %s", (visitor,)).fetchone()
            if known is None:
                return None
        rows = conn.execute(
            f"""
            WITH conv AS ({_PER_CONVERSATION})
            SELECT conv.id, conv.session_id, conv.mode, conv.messages, conv.first_message,
                   conv.last_message, conv.handoffs, conv.inquiries,
                   (SELECT left(m.content, {PREVIEW_CHARS}) FROM messages m
                    WHERE m.conversation_id = conv.id AND m.role = 'user'
                    ORDER BY m.id LIMIT 1) AS preview
            FROM conv
            WHERE conv.visitor_id IS NOT DISTINCT FROM %(visitor)s
            ORDER BY coalesce(conv.last_message, conv.created_at) DESC, conv.id DESC
            """,
            {**_MODE_PARAMS, "visitor": None if anonymous else visitor},
        ).fetchall()
    keys = ("id", "session_id", "mode", "messages", "first_message", "last_message",
            "handoffs", "inquiries", "preview")
    conversations = []
    for row in rows:
        entry = dict(zip(keys, row, strict=False))
        entry["session_id"] = str(entry["session_id"])
        conversations.append(entry)
    return {
        "visitor_id": None if anonymous else str(visitor),
        "total": len(conversations),
        "conversations": conversations,
    }


def conversation_detail(conversation_id: int):
    """The whole conversation, messages in order, and the inquiries raised in it.
    None for an unknown id."""
    if not 0 < conversation_id <= CONVERSATION_ID_MAX:
        return None
    with connect() as conn:
        head = conn.execute(
            f"SELECT c.id, c.session_id, c.visitor_id, c.started_at, {_EFFECTIVE_MODE} "
            "FROM conversations c WHERE c.id = %(id)s",
            {**_MODE_PARAMS, "id": conversation_id},
        ).fetchone()
        if head is None:
            return None
        messages = conn.execute(
            "SELECT id, role, content, created_at, reply_kind, by_admin, rating FROM messages "
            "WHERE conversation_id = %s ORDER BY id",
            (conversation_id,),
        ).fetchall()
        sources = sources_by_message(
            conn, [m[0] for m in messages if m[1] == "assistant" and not m[5]]
        )
        inquiries = conn.execute(
            "SELECT i.id, q.id, q.question, i.status, i.created_at FROM admin_inquiries i "
            "JOIN unanswered_questions q ON q.id = i.unanswered_question_id "
            "WHERE i.conversation_id = %s ORDER BY i.created_at, i.id",
            (conversation_id,),
        ).fetchall()
    cid, session_id, visitor_id, started_at, mode = head
    return {
        "id": cid,
        "session_id": str(session_id),
        "visitor_id": str(visitor_id) if visitor_id is not None else None,
        "started_at": started_at,
        "mode": mode,
        # rating: the customer's "up" / "down" / None; sources: what a bot reply was
        # built from (app/retrieval/sources.py), [] for other messages and older replies
        "messages": [
            {"id": mid, "role": role, "text": text, "created_at": at, "reply_kind": kind,
             "by_admin": by_admin, "rating": rating_name(rating),
             "sources": sources.get(mid, [])}
            for mid, role, text, at, kind, by_admin, rating in messages
        ],
        "inquiries": [
            {"inquiry_id": iid, "ledger_id": lid, "topic": topic, "status": status,
             "created_at": at}
            for iid, lid, topic, status, at in inquiries
        ],
    }


def list_conversations(mode, limit: int, offset: int, search: str = "") -> dict:
    """Waiting first, then latest activity. A team reply clears pending customer
    messages globally. The inbox also tracks the last customer message seen in
    this browser, so simply reading a thread never writes to the database.
    """
    with connect() as conn:
        rows = conn.execute(
            f"""
            WITH activity AS (
                SELECT c.id, c.visitor_id, {_EFFECTIVE_MODE} AS mode, c.mode_updated_at,
                       count(m.id) AS messages, coalesce(max(m.created_at), c.started_at) AS last_message_at,
                       max(m.id) FILTER (WHERE m.role = 'user') AS customer_id,
                       max(m.id) FILTER (WHERE m.by_admin) AS admin_id,
                       %(search)s = '' OR bool_or(strpos(lower(m.content), lower(%(search)s)) > 0) AS found
                FROM conversations c LEFT JOIN messages m ON m.conversation_id = c.id
                GROUP BY c.id
            ), filtered AS (
                SELECT * FROM activity
                WHERE found AND (%(mode)s::text IS NULL OR mode = %(mode)s)
            ), page AS (
                SELECT * FROM filtered
                ORDER BY (mode = 'waiting_human') DESC, last_message_at DESC, id DESC
                LIMIT %(limit)s OFFSET %(offset)s
            )
            SELECT (SELECT count(*) FROM filtered),
                   (SELECT count(*) FROM activity WHERE mode = 'waiting_human'),
                   p.id, p.visitor_id, p.mode, p.mode_updated_at, p.messages, p.last_message_at,
                   (SELECT left(m.content, {PREVIEW_CHARS}) FROM messages m
                    WHERE m.conversation_id = p.id ORDER BY m.created_at DESC, m.id DESC LIMIT 1),
                   p.customer_id, coalesce(p.customer_id > coalesce(p.admin_id, 0), false)
            FROM (VALUES (1)) AS anchor(n) LEFT JOIN page p ON true
            ORDER BY (p.mode = 'waiting_human') DESC, p.last_message_at DESC, p.id DESC
            """,
            {**_MODE_PARAMS, "mode": mode, "limit": limit, "offset": offset, "search": search},
        ).fetchall()
    # The outer join preserves both counts even on an empty page.
    total, waiting = rows[0][:2]
    keys = ("id", "visitor_id", "mode", "mode_updated_at", "messages", "last_message_at",
            "preview", "last_customer_id", "unread")
    conversations = []
    for row in rows:
        if row[2] is None:
            continue
        entry = dict(zip(keys, row[2:], strict=True))
        if entry["visitor_id"] is not None:
            entry["visitor_id"] = str(entry["visitor_id"])
        conversations.append(entry)
    return {"conversations": conversations, "total": total, "waiting_human": waiting}


def add_admin_message(conversation_id: int, text: str):
    """The team's message in the conversation: stored as an assistant message with reply
    kind normal and by_admin, and the conversation goes to 'human' at now(), in one
    transaction under the row lock. Returns {"message", "mode", "previous_mode"}
    (previous_mode is the effective mode before), or None for an unknown id. The caller
    has trimmed and checked `text`."""
    if not 0 < conversation_id <= CONVERSATION_ID_MAX:
        return None
    with connect() as conn:
        locked = lock_mode(conn, conversation_id)
        if locked is None:
            return None
        mode, updated_at, now = locked
        previous = effective_mode(mode, updated_at, now)
        mid, role, content, at, kind, by_admin = conn.execute(
            "INSERT INTO messages (conversation_id, role, content, reply_kind, by_admin) "
            "VALUES (%s, 'assistant', %s, 'normal', true) "
            "RETURNING id, role, content, created_at, reply_kind, by_admin",
            (conversation_id, text),
        ).fetchone()
        conn.execute(
            "UPDATE conversations SET mode = 'human', mode_updated_at = %s WHERE id = %s",
            (now, conversation_id),
        )
    return {
        "message": {"id": mid, "role": role, "text": content, "created_at": at,
                    "reply_kind": kind, "by_admin": by_admin},
        "mode": "human",
        "previous_mode": previous,
    }


class MarkAnsweredError(ValueError):
    """The inquiry cannot be marked answered; nothing was written. `reason`:
    not_waiting (already answered or delivered) or no_team_reply."""

    def __init__(self, message, reason):
        super().__init__(message)
        self.reason = reason


INQUIRY_ID_MAX = 2**63 - 1  # admin_inquiries.id is a bigint


def mark_inquiry_answered(conversation_id: int, inquiry_id: int):
    """A team member answered the customer's question directly in the conversation:
    record the team's latest message there (sent after the inquiry was raised) as the
    inquiry's answer, and mark it delivered, so it no longer waits. The ledger question
    is not changed: other customers may still wait on it. Returns {"inquiry_id",
    "status", "admin_answer"}, None for an unknown inquiry or one of another
    conversation; raises MarkAnsweredError (nothing written) otherwise."""
    if not (0 < conversation_id <= CONVERSATION_ID_MAX and 0 < inquiry_id <= INQUIRY_ID_MAX):
        return None
    with connect() as conn:
        found = conn.execute(
            "SELECT status, created_at FROM admin_inquiries "
            "WHERE id = %s AND conversation_id = %s FOR UPDATE",
            (inquiry_id, conversation_id),
        ).fetchone()
        if found is None:
            return None
        status, raised_at = found
        if status != "waiting":
            raise MarkAnsweredError(f"inquiry {inquiry_id} is already {status}", "not_waiting")
        reply = conn.execute(
            "SELECT content FROM messages WHERE conversation_id = %s AND by_admin "
            "AND role = 'assistant' AND created_at > %s ORDER BY id DESC LIMIT 1",
            (conversation_id, raised_at),
        ).fetchone()
        if reply is None:
            raise MarkAnsweredError(
                "no team reply in this conversation since the question was asked: "
                "reply to the customer first", "no_team_reply")
        conn.execute(
            "UPDATE admin_inquiries SET status = 'delivered', admin_answer = %s, "
            "answered_at = now(), delivered_at = now(), delivery_error = NULL WHERE id = %s",
            (reply[0], inquiry_id),
        )
    return {"inquiry_id": inquiry_id, "status": "delivered", "admin_answer": reply[0]}


def return_to_bot(conversation_id: int):
    """Give the conversation back to the bot (stored mode 'bot'; mode_updated_at is left
    as it is, like an auto-resume). `changed` is true when the effective mode before was
    not 'bot'. None for an unknown id."""
    if not 0 < conversation_id <= CONVERSATION_ID_MAX:
        return None
    with connect() as conn:
        locked = lock_mode(conn, conversation_id)
        if locked is None:
            return None
        mode, updated_at, now = locked
        previous = effective_mode(mode, updated_at, now)
        conn.execute("UPDATE conversations SET mode = 'bot' WHERE id = %s", (conversation_id,))
    return {"conversation_id": conversation_id, "previous_mode": previous, "mode": "bot",
            "changed": previous != "bot"}
