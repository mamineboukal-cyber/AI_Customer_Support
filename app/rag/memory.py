from dotenv import load_dotenv

from app.core.db import connect
from app.rag.handoff import effective_mode

load_dotenv()

HISTORY_LIMIT = 6

# `with _connect() as conn:` is one transaction on a pooled connection (app/core/db.py). The
# other modules import this name, so tests can replace it in one place per module.
_connect = connect


def _visitor(conn, visitor_id):
    """The id of an existing visitor, else of a new one. An unknown id is never
    inserted: like session ids, visitor ids are only ever created by the database."""
    if visitor_id is not None:
        row = conn.execute("SELECT id FROM visitors WHERE id = %s", (visitor_id,)).fetchone()
        if row:
            return row[0]
    return conn.execute("INSERT INTO visitors DEFAULT VALUES RETURNING id").fetchone()[0]


def open_conversation(session_id=None, visitor_id=None):
    """Return (conversation_id, session_id, visitor_id), in one transaction.

    - Known session_id sent with its own visitor_id: that conversation.
    - Known session_id with another visitor_id, or none: a NEW conversation, as for an
      unknown session_id. A session id alone is not enough to continue (or read)
      someone's conversation, and their visitor id is never given away.
    - A conversation without a visitor (from before visitors existed) is linked to the
      visitor sent, or a new one.
    - Missing or unknown session_id: a new conversation, linked to the visitor sent
      if it exists, else to a new visitor.
    Unknown ids are never reused: the database creates every id."""
    with _connect() as conn:
        if session_id is not None:
            row = conn.execute(
                "SELECT id, session_id, visitor_id FROM conversations WHERE session_id = %s "
                "FOR UPDATE",
                (session_id,),
            ).fetchone()
            if row and (row[2] is None or str(row[2]) == str(visitor_id)):
                conversation_id, session_id, owner = row
                if owner is None:
                    owner = _visitor(conn, visitor_id)
                    conn.execute(
                        "UPDATE conversations SET visitor_id = %s WHERE id = %s",
                        (owner, conversation_id),
                    )
                return conversation_id, session_id, owner
        visitor_id = _visitor(conn, visitor_id)
        conversation_id, session_id = conn.execute(
            "INSERT INTO conversations (visitor_id) VALUES (%s) RETURNING id, session_id",
            (visitor_id,),
        ).fetchone()
        return conversation_id, session_id, visitor_id


def session_owner(session_id):
    """The visitor of the conversation with this session_id, or None. For trusted
    callers that already hold the session (the command line, tests), never for a
    request from a customer page: there the visitor id must come from the page."""
    if session_id is None:
        return None
    with _connect() as conn:
        row = conn.execute(
            "SELECT visitor_id FROM conversations WHERE session_id = %s", (session_id,)
        ).fetchone()
    return row[0] if row else None


def get_or_create_conversation(session_id=None):
    """Return (conversation_id, session_id); start a new conversation if needed
    (see open_conversation, which also returns the visitor). Trusted callers only:
    the session id alone continues its conversation here."""
    return open_conversation(session_id, session_owner(session_id))[:2]


def save_message(conversation_id, role, content, reply_kind=None):
    """Store one message; returns its id. reply_kind is required for assistant
    messages and must be None for the others (enforced by the database)."""
    with _connect() as conn:
        return insert_message(conn, conversation_id, role, content, reply_kind)


def insert_message(conn, conversation_id, role, content, reply_kind=None, created_at=None):
    """save_message() in the caller's transaction. created_at=None means the database's
    now() (the column default)."""
    return conn.execute(
        "INSERT INTO messages (conversation_id, role, content, reply_kind, created_at) "
        "VALUES (%s, %s, %s, %s, COALESCE(%s::timestamptz, now())) RETURNING id",
        (conversation_id, role, content, reply_kind, created_at),
    ).fetchone()[0]


def get_history(conversation_id, limit=HISTORY_LIMIT):
    # newest `limit` messages, returned oldest first
    with _connect() as conn:
        return conn.execute(
            "SELECT role, content FROM ("
            "  SELECT id, role, content FROM messages"
            "  WHERE conversation_id = %s ORDER BY id DESC LIMIT %s"
            ") AS last ORDER BY id",
            (conversation_id, limit),
        ).fetchall()


MESSAGE_ID_MAX = 2**63 - 1  # messages.id is a bigint


def messages_after(session_id, visitor_id, after=0, limit=100):
    """The customer page's view of its own conversation: (messages, has_more), or None.

    None unless the conversation with this session_id belongs to exactly this visitor
    (a conversation without a visitor is never shown). Messages with id > after,
    oldest first, user and assistant only, at most `limit`. Read-only: the connection
    is read-only, so this can never create a visitor or a conversation."""
    found = messages_and_mode(session_id, visitor_id, after, limit)
    return found and found[:2]


def messages_and_mode(session_id, visitor_id, after=0, limit=100, now=None):
    """messages_after() plus the conversation's mode: (messages, has_more, mode), or
    None. The mode is the one the customer's next message would meet (app/rag/handoff.py):
    a waiting_human or human mode that has run out by `now` (None: the database's now())
    is reported as 'bot', although it is only stored as 'bot' at that next message."""
    after = min(after, MESSAGE_ID_MAX)
    with _connect() as conn:
        conn.read_only = True
        owned = conn.execute(
            "SELECT id, mode, mode_updated_at, COALESCE(%s::timestamptz, now()) "
            "FROM conversations WHERE session_id = %s AND visitor_id = %s",
            (now, session_id, visitor_id),
        ).fetchone()
        if owned is None:
            return None
        rows = conn.execute(
            "SELECT id, role, content, created_at, reply_kind, by_admin, rating FROM messages "
            "WHERE conversation_id = %s AND id > %s AND role IN ('user', 'assistant') "
            "ORDER BY id LIMIT %s",
            (owned[0], after, limit + 1),
        ).fetchall()
    keys = ("id", "role", "text", "created_at", "reply_kind", "by_admin", "rating")
    mode = effective_mode(*owned[1:])
    messages = []
    for row in rows[:limit]:
        message = dict(zip(keys, row, strict=False))
        message["rating"] = rating_name(message["rating"])
        messages.append(message)
    return messages, len(rows) > limit, mode


# messages.rating (migration 0017): the API's words for the stored numbers
RATINGS = {"up": 1, "down": -1}
NOT_RATABLE = object()  # rate_message(): nothing this visitor may rate


def rating_name(value):
    """"up", "down" or None for a stored rating."""
    return {1: "up", -1: "down"}.get(value)


def rate_message(session_id, visitor_id, message_id, rating):
    """The customer's rating of one bot reply: "up", "down", or None to take it back.
    One rating per reply; a new one replaces it. Returns the rating stored, or
    NOT_RATABLE when the conversation is not this visitor's, the message is not in it,
    or it is not a bot reply (a customer message, a team member's message)."""
    if not 0 < message_id <= MESSAGE_ID_MAX:
        return NOT_RATABLE
    value = None if rating is None else RATINGS[rating]
    with _connect() as conn:
        row = conn.execute(
            "UPDATE messages m SET rating = %s, "
            "rated_at = CASE WHEN %s::smallint IS NULL THEN NULL ELSE now() END "
            "FROM conversations c "
            "WHERE m.id = %s AND m.conversation_id = c.id AND c.session_id = %s "
            "AND c.visitor_id = %s AND m.role = 'assistant' AND NOT m.by_admin "
            "RETURNING m.rating",
            (value, value, message_id, session_id, visitor_id),
        ).fetchone()
    return NOT_RATABLE if row is None else rating_name(row[0])

