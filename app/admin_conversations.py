"""Database reads behind GET /admin/visitors and GET /admin/conversations (app/admin_api.py).

Read-only: nothing here writes.
"""
import uuid

from app.rag.memory import _connect

PREVIEW_CHARS = 100
CONVERSATION_ID_MAX = 2**63 - 1  # conversations.id is a bigint
ANONYMOUS = "null"  # the path word for conversations without a visitor

# One row per conversation with its message statistics. Aggregating per conversation
# first keeps the visitor totals right (no join fan-out between conversations and messages).
_PER_CONVERSATION = """
    SELECT c.id, c.session_id, c.visitor_id, c.started_at AS created_at,
           count(m.id) AS messages,
           min(m.created_at) AS first_message,
           max(m.created_at) AS last_message,
           count(*) FILTER (WHERE m.role = 'assistant' AND m.reply_kind = 'handoff') AS handoffs,
           count(*) FILTER (WHERE m.role = 'assistant' AND m.reply_kind = 'inquiry') AS inquiries
    FROM conversations c LEFT JOIN messages m ON m.conversation_id = c.id
    GROUP BY c.id
"""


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
    with _connect() as conn:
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
            LIMIT %s OFFSET %s
            """,
            (limit, offset),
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
        entry = dict(zip(keys, row))
        entry["id"] = str(entry["id"]) if entry["id"] is not None else None
        visitors.append(entry)
    return {"total": total, "limit": limit, "offset": offset, "visitors": visitors}


def visitor_conversations(visitor):
    """The conversations of one visitor (a uuid.UUID, or ANONYMOUS), newest first.
    None when that visitor does not exist; ANONYMOUS always exists (maybe empty)."""
    anonymous = visitor == ANONYMOUS
    with _connect() as conn:
        if not anonymous:
            known = conn.execute("SELECT 1 FROM visitors WHERE id = %s", (visitor,)).fetchone()
            if known is None:
                return None
        rows = conn.execute(
            f"""
            WITH conv AS ({_PER_CONVERSATION})
            SELECT conv.id, conv.session_id, conv.messages, conv.first_message,
                   conv.last_message, conv.handoffs, conv.inquiries,
                   (SELECT left(m.content, {PREVIEW_CHARS}) FROM messages m
                    WHERE m.conversation_id = conv.id AND m.role = 'user'
                    ORDER BY m.id LIMIT 1) AS preview
            FROM conv
            WHERE conv.visitor_id IS NOT DISTINCT FROM %s
            ORDER BY coalesce(conv.last_message, conv.created_at) DESC, conv.id DESC
            """,
            (None if anonymous else visitor,),
        ).fetchall()
    keys = ("id", "session_id", "messages", "first_message", "last_message",
            "handoffs", "inquiries", "preview")
    conversations = []
    for row in rows:
        entry = dict(zip(keys, row))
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
    with _connect() as conn:
        head = conn.execute(
            "SELECT id, session_id, visitor_id, started_at FROM conversations WHERE id = %s",
            (conversation_id,),
        ).fetchone()
        if head is None:
            return None
        messages = conn.execute(
            "SELECT id, role, content, created_at, reply_kind, by_admin FROM messages "
            "WHERE conversation_id = %s ORDER BY id",
            (conversation_id,),
        ).fetchall()
        inquiries = conn.execute(
            "SELECT i.id, q.id, q.question, i.status FROM admin_inquiries i "
            "JOIN unanswered_questions q ON q.id = i.unanswered_question_id "
            "WHERE i.conversation_id = %s ORDER BY i.created_at, i.id",
            (conversation_id,),
        ).fetchall()
    cid, session_id, visitor_id, started_at = head
    return {
        "id": cid,
        "session_id": str(session_id),
        "visitor_id": str(visitor_id) if visitor_id is not None else None,
        "started_at": started_at,
        "messages": [
            {"id": mid, "role": role, "text": text, "created_at": at, "reply_kind": kind,
             "by_admin": by_admin}
            for mid, role, text, at, kind, by_admin in messages
        ],
        "inquiries": [
            {"inquiry_id": iid, "ledger_id": lid, "topic": topic, "status": status}
            for iid, lid, topic, status in inquiries
        ],
    }
