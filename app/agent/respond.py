"""One customer message: respond() answers it, chat_turn() also stores the conversation.

Talk to the bot in a terminal with `python -m app.agent.respond`."""
import logging
import time
from dataclasses import dataclass

from app.agent import llm
from app.agent.graph import GRAPH_STEP_LIMIT, agent_graph
from app.agent.prompts import support_config
from app.agent.results import AnswerResult, error_result, handoff_result
from app.core.db import connect
from app.core.llm_types import Message
from app.core.privacy import mask_pii
from app.core.tracing import traceable
from app.retrieval.sources import save_sources_safely
from app.services.conversations import (
    get_history,
    insert_message,
    open_conversation,
    session_owner,
)
from app.services.handoff import close_turn, open_turn
from app.services.inquiries import link_inquiry_message, record_inquiry, take_new_inquiry_id
from app.services.settings import store_facts, ui_text

__all__ = ["AnswerResult", "ChatTurn", "answer", "chat", "chat_turn", "error_result",
           "handoff_result", "respond"]

log = logging.getLogger(__name__)

HISTORY_LIMIT = 6


@traceable(run_type="chain", name="respond")
def respond(question, history=None):
    """Answer one customer message. `history` is a list of (role, text) pairs,
    role being "user" or "assistant". Returns an AnswerResult. Reads the store facts
    and searches; writes nothing: recording an inquiry is chat()'s job."""
    messages = []
    for role, text in (history or [])[-HISTORY_LIMIT:]:
        role = "assistant" if role == "assistant" else "user"
        # a window cut in the middle of a pair can start with an assistant message
        if not messages and role == "assistant":
            continue
        messages.append(Message(role, text))
    messages.append(Message("user", question))
    conversation = [question] + [text for _, text in (history or [])[-HISTORY_LIMIT:]]

    try:
        # read on every question, so an admin's change applies to the next one
        facts = store_facts()
        # the name the chat page shows (ui setting bot_name): "what is your name?"
        bot_name = ui_text("bot_name")
        state = agent_graph().invoke(
            {
                "messages": messages,
                "options": support_config(facts, bot_name),
                "conversation": conversation,
                "documents": list(facts.values()),
                "retrieved": [],
                "sources": [],
                "searched": False,
                "topic": None,
                "corrections": 0,
                "turns": 0,
                "deadline": time.monotonic() + llm.CHAT_DEADLINE_SECONDS,
            },
            {"recursion_limit": GRAPH_STEP_LIMIT},
        )
        return state["result"]
    except Exception as e:
        log.exception("model error: %s", e)
        return error_result()


def answer(question, history=None):
    """The reply text only (see respond())."""
    return respond(question, history).reply


@dataclass(frozen=True)
class ChatTurn:
    reply: str
    # messages.reply_kind: "normal", "inquiry" (an inquiry was recorded and the reply
    # promises to come back), "handoff" or "error"
    reply_kind: str
    session_id: object  # uuid.UUID
    visitor_id: object  # uuid.UUID
    # ids of the two stored messages: the page polls GET /chat/{session}/messages
    # with after=reply_message_id to see later messages (an admin's answer)
    user_message_id: int | None = None
    reply_message_id: int | None = None
    # the conversation's mode after this turn (app/services/handoff.py): "bot",
    # "waiting_human" or "human"
    mode: str = "bot"
    # True when the bot did not answer (mode waiting_human or human): only the customer's
    # message was stored, `reply` is the waiting_human_notice text, reply_message_id None
    bot_silent: bool = False


def chat_turn(question, session_id=None, visitor_id=None, now=None):
    """One turn of a stored conversation. Returns a ChatTurn.

    Outside bot mode (and before the mode has run out) the bot is silent: the question is
    saved, nothing else happens (no model call, no inquiry, no reply stored). Otherwise:
    read history, answer, save both messages (the reply with its kind); a handoff puts
    the conversation in waiting_human. `now` is a fake clock for tests (None: the
    database's now()); it is used for the mode rules and as the time of this turn's
    messages and mode change."""
    conversation_id, session_id, visitor_id = open_conversation(session_id, visitor_id)
    # the mode is read, and a run-out mode ended, in the same transaction that saves a
    # silent turn's message, with the conversation row locked (handoff.open_turn)
    with connect() as conn:
        mode = open_turn(conn, conversation_id, now)
        if mode != "bot":
            user_message_id = insert_message(conn, conversation_id, "user", question,
                                             created_at=now)
    if mode != "bot":
        return ChatTurn(ui_text("waiting_human_notice"), "handoff", session_id, visitor_id,
                        user_message_id, None, mode, True)

    # the model and the traces see the texts without emails, phones and card numbers;
    # the database keeps them as written (app/core/privacy.py)
    history = [(role, mask_pii(text)) for role, text in get_history(conversation_id,
                                                                     HISTORY_LIMIT)]
    result = respond(mask_pii(question), history)
    reply, kind = result.reply, result.kind
    new_inquiry_id = None
    if result.inquiry_topic:
        try:
            if record_inquiry(conversation_id, result.inquiry_topic):
                kind = "inquiry"
                new_inquiry_id = take_new_inquiry_id()  # None: it already waited
            else:
                # the admin ignores this question: do not promise to come back
                reply, kind = ui_text("handoff_notice"), "handoff"
        except Exception as e:
            log.exception("could not record the inquiry: %s", e)
            reply, kind = ui_text("error_message"), "error"
    # saved after answering, so `history` never contains the current question; the mode
    # change (a handoff starts waiting_human) is in the same transaction, row locked
    with connect() as conn:
        mode = close_turn(conn, conversation_id, kind, now)
        user_message_id = insert_message(conn, conversation_id, "user", question,
                                         created_at=now)
        reply_message_id = insert_message(conn, conversation_id, "assistant", reply, kind,
                                          created_at=now)
        # what the reply was built from, for the dashboard; only when the reply sent is
        # the model's own (not a handoff or error text that replaced it)
        if reply == result.reply:
            save_sources_safely(conn, reply_message_id, result.sources)
    if new_inquiry_id is not None:
        try:
            # the dashboard shows exactly this message as the one that raised the inquiry;
            # without the link it falls back to guessing by time
            link_inquiry_message(new_inquiry_id, user_message_id)
        except Exception as e:
            log.exception("could not link the inquiry to its message: %s", e)
    return ChatTurn(reply, kind, session_id, visitor_id, user_message_id, reply_message_id,
                    mode)


def chat(question, session_id=None):
    """chat_turn() for trusted callers (the command line) that only need
    (reply, session_id): the session id alone continues its conversation here."""
    turn = chat_turn(question, session_id, session_owner(session_id))
    return turn.reply, turn.session_id


if __name__ == "__main__":
    session_id = None
    while True:
        question = input("you: ")
        if not question:
            break
        reply, session_id = chat(question, session_id)
        print("bot:", reply)
    if session_id:
        print("conversation:", session_id)
