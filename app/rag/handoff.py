"""Conversation mode: who answers the customer (conversations.mode, migration 0013).

- 'bot': the bot answers. Every conversation starts here.
- 'waiting_human': the bot's reply was a handoff; the bot stays silent while the
  customer waits for the support team.
- 'human': a team member is replying; the bot stays silent.

mode_updated_at is the time of the last admin-relevant activity: the handoff when the
conversation went to waiting_human, the team's last message while human. A customer
message is not such activity and never changes it.

Auto-resume: a customer message that arrives MORE than WAITING_HUMAN_RESUME (in
waiting_human) or HUMAN_SILENCE_RESUME (in human) after mode_updated_at puts the
conversation back in 'bot' and is answered by the bot. Exactly the duration is still
silent. mode_updated_at is kept as it was (it still says when the team was last
active); NULL there outside bot mode counts as run out.

The helpers that touch the database run in the caller's transaction (`conn`), so the
caller saves the customer's message in the same transaction, under the same row lock.
"""
from datetime import timedelta

WAITING_HUMAN_RESUME = timedelta(hours=2)
HUMAN_SILENCE_RESUME = timedelta(minutes=30)

MODES = ("bot", "waiting_human", "human")
_RESUME_AFTER = {"waiting_human": WAITING_HUMAN_RESUME, "human": HUMAN_SILENCE_RESUME}


def bot_resumes(mode, mode_updated_at, now):
    """True when a customer message arriving at `now` ends a silent mode."""
    if mode == "bot":
        return False
    if mode_updated_at is None:
        return True
    return now - mode_updated_at > _RESUME_AFTER[mode]


def effective_mode(mode, mode_updated_at, now):
    """The mode the customer's next message would meet at `now` (without changing it)."""
    return "bot" if bot_resumes(mode, mode_updated_at, now) else mode


def lock_mode(conn, conversation_id, now=None):
    """(mode, mode_updated_at, now) of a conversation, its row locked (FOR UPDATE) until
    the end of `conn`'s transaction. now=None means the database's now()."""
    return conn.execute(
        "SELECT mode, mode_updated_at, COALESCE(%s::timestamptz, now()) FROM conversations "
        "WHERE id = %s FOR UPDATE",
        (now, conversation_id),
    ).fetchone()


def open_turn(conn, conversation_id, now=None):
    """Start of a customer turn: lock the conversation and return the mode the turn runs
    in. A silent mode that has run out is ended here ('bot' is returned); anything other
    than 'bot' means the bot stays silent."""
    mode, mode_updated_at, at = lock_mode(conn, conversation_id, now)
    if bot_resumes(mode, mode_updated_at, at):
        # mode_updated_at is kept: it still says when the team was last active
        conn.execute("UPDATE conversations SET mode = 'bot' WHERE id = %s", (conversation_id,))
        return "bot"
    return mode


def close_turn(conn, conversation_id, reply_kind, now=None):
    """End of a turn the bot answered: lock the conversation and return its mode after
    the reply. A handoff in bot mode starts waiting_human at `now`. Errors and inquiries
    change nothing, and neither does a handoff when a team member took the conversation
    over while the bot was answering."""
    mode, _, at = lock_mode(conn, conversation_id, now)
    if mode == "bot" and reply_kind == "handoff":
        conn.execute(
            "UPDATE conversations SET mode = 'waiting_human', mode_updated_at = %s "
            "WHERE id = %s",
            (at, conversation_id),
        )
        return "waiting_human"
    return mode
