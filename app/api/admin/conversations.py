"""Visitors and conversations, and the team's message and return-to-bot write."""
from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.api.admin.common import DetailErrorRoute, _error
from app.services import admin_conversations, handoff

router = APIRouter(route_class=DetailErrorRoute)


@router.get("/visitors")
def list_visitors(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    """One entry per visitor, most recently active first. Conversations without a
    visitor are one entry whose id is null."""
    try:
        return admin_conversations.list_visitors(limit, offset)
    except Exception as e:
        return _error(500, f"could not list the visitors: {type(e).__name__}: {e}")


@router.get("/visitors/{visitor_id}/conversations")
def visitor_conversations(visitor_id: str):
    """One visitor's conversations, newest first. The word null means the conversations
    that have no visitor."""
    visitor = admin_conversations.parse_visitor_id(visitor_id)
    not_found = _error(404, f"visitor {visitor_id} not found")
    if visitor is None:
        return not_found
    try:
        found = admin_conversations.visitor_conversations(visitor)
    except Exception as e:
        return _error(500, f"could not list the conversations: {type(e).__name__}: {e}")
    return found if found is not None else not_found


@router.get("/conversations/{conversation_id}")
def conversation_detail(conversation_id: str):
    """The whole conversation in order, and the inquiries raised in it."""
    not_found = _error(404, f"conversation {conversation_id} not found")
    if not (conversation_id.isascii() and conversation_id.isdigit()):
        return not_found
    try:
        found = admin_conversations.conversation_detail(int(conversation_id))
    except Exception as e:
        return _error(500, f"could not read the conversation: {type(e).__name__}: {e}")
    return found if found is not None else not_found


@router.get("/conversations")
def list_conversations(mode: str | None = Query(None), limit: int = Query(20, ge=1, le=100),
                       offset: int = Query(0, ge=0), q: str = Query("", max_length=200)):
    """Search message text, prioritizing conversations waiting for a human."""
    if mode is not None and mode not in handoff.MODES:
        return _error(422, f"invalid request: mode: must be one of {', '.join(handoff.MODES)}")
    try:
        return admin_conversations.list_conversations(mode, limit, offset, q.strip())
    except Exception as e:
        return _error(500, f"could not list the conversations: {type(e).__name__}: {e}")


class AdminMessage(BaseModel):
    text: str


def _conversation_id(raw: str):
    """The id as an int, or None when the text cannot be one (a 404 like the detail route)."""
    return int(raw) if raw.isascii() and raw.isdigit() else None


@router.post("/conversations/{conversation_id}/messages")
def post_admin_message(conversation_id: str, body: AdminMessage):
    """A team member's message in the conversation; it goes to 'human'. No model call."""
    not_found = _error(404, f"conversation {conversation_id} not found")
    cid = _conversation_id(conversation_id)
    if cid is None:
        return not_found
    text = body.text.strip()
    if not text:
        return _error(400, "the message is empty")
    if len(text) > admin_conversations.MESSAGE_MAX_CHARS:
        return _error(400, f"the message is too long: the limit is "
                           f"{admin_conversations.MESSAGE_MAX_CHARS} characters")
    try:
        done = admin_conversations.add_admin_message(cid, text)
    except Exception as e:
        return _error(500, f"could not send the message: {type(e).__name__}: {e}")
    return done if done is not None else not_found


@router.post("/conversations/{conversation_id}/return-to-bot")
def return_conversation_to_bot(conversation_id: str):
    """Give the conversation back to the bot."""
    not_found = _error(404, f"conversation {conversation_id} not found")
    cid = _conversation_id(conversation_id)
    if cid is None:
        return not_found
    try:
        done = admin_conversations.return_to_bot(cid)
    except Exception as e:
        return _error(500, f"could not return the conversation to the bot: {type(e).__name__}: {e}")
    return done if done is not None else not_found


@router.post("/conversations/{conversation_id}/inquiries/{inquiry_id}/mark-answered")
def mark_inquiry_answered(conversation_id: str, inquiry_id: str):
    """The team answered this inquiry in the conversation: its latest team message becomes
    the inquiry's answer and the inquiry is delivered. 409 when it is not waiting or the
    team has not replied since it was raised."""
    not_found = _error(404, f"inquiry {inquiry_id} not found in conversation {conversation_id}")
    cid, iid = _conversation_id(conversation_id), _conversation_id(inquiry_id)
    if cid is None or iid is None:
        return not_found
    try:
        done = admin_conversations.mark_inquiry_answered(cid, iid)
    except admin_conversations.MarkAnsweredError as e:
        return _error(409, str(e))
    except Exception as e:
        return _error(500, f"could not mark the inquiry answered: {type(e).__name__}: {e}")
    return done if done is not None else not_found
