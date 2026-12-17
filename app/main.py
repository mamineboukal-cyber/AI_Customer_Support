import logging
import os
from contextlib import asynccontextmanager
from typing import Literal
from uuid import UUID

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from slowapi.errors import RateLimitExceeded

from app.admin_api import router as admin_router
from app.agent.respond import chat_turn
from app.core.auth import require_admin
from app.core.auth import router as auth_router
from app.core.db import close_pools
from app.core.limits import CHAT_RATE_LIMIT, RATING_RATE_LIMIT, limiter, rate_limit_exceeded
from app.services.admin_conversations import MESSAGE_MAX_CHARS
from app.services.conversations import NOT_RATABLE, messages_and_mode, rate_message
from app.services.settings import ui_settings

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(_app):
    yield
    close_pools()


app = FastAPI(title="PolyChat AI", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded)
# POST /admin/login is open; every other admin route needs the admin's token (app/core/auth.py)
app.include_router(auth_router, prefix="/admin")
app.include_router(admin_router, prefix="/admin", dependencies=[Depends(require_admin)])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MESSAGE_MAX_CHARS)
    # Both ids are created by the server: a missing or unknown one gets a new id,
    # returned in the response; a malformed one is a 422.
    session_id: UUID | None = None
    visitor_id: UUID | None = None


@app.get("/health")
def health():
    return {"message": "ok!"}

@app.get("/settings")
def public_settings():
    """The chat page's texts (ui settings only; store facts are never sent here)."""
    try:
        return ui_settings()
    except Exception as e:
        return JSONResponse(
            {"detail": f"could not read the settings: {type(e).__name__}"}, status_code=500
        )


@app.post("/chat")
@limiter.limit(CHAT_RATE_LIMIT)
def chat_endpoint(request: Request, body: ChatRequest):
    turn = chat_turn(body.message, body.session_id, body.visitor_id)
    return {
        "reply": turn.reply,
        "session_id": str(turn.session_id),
        "visitor_id": str(turn.visitor_id),
        "reply_kind": turn.reply_kind,
        "handoff": turn.reply_kind == "handoff",
        "inquiry": turn.reply_kind == "inquiry",
        # new fields (older clients ignore them): the ids of the two stored messages
        "user_message_id": turn.user_message_id,
        "reply_message_id": turn.reply_message_id,
        # new fields: the conversation's mode after this turn, and whether the bot stayed
        # silent (waiting_human or human: `reply` is then the waiting_human_notice text)
        "mode": turn.mode,
        "bot_silent": turn.bot_silent,
    }


MESSAGES_PER_CALL = 100
NOT_FOUND = {"detail": "conversation not found"}


def _uuid(raw):
    """A UUID in its usual 36-character form, else None."""
    if raw is None or len(raw) != 36:
        return None
    try:
        return UUID(raw)
    except ValueError:
        return None


@app.get("/chat/{session_id}/messages")
def new_messages(session_id: str, visitor_id: str | None = None, after: str = "0"):
    """Messages after `after` (a message id; 0 = all), oldest first, at most 100.
    Only the conversation's own visitor can read it: every other case, including an
    unknown session or a malformed id, is the same 404, so nobody can probe sessions."""
    if not (after.isascii() and after.isdigit()):
        return JSONResponse(
            {"detail": "after must be a message id (a whole number, 0 or more)"}, status_code=422
        )
    session, visitor = _uuid(session_id), _uuid(visitor_id)
    if session is None or visitor is None:
        return JSONResponse(NOT_FOUND, status_code=404)
    try:
        found = messages_and_mode(session, visitor, int(after), MESSAGES_PER_CALL)
    except Exception as e:
        return JSONResponse(
            {"detail": f"could not read the messages: {type(e).__name__}"}, status_code=500
        )
    if found is None:
        return JSONResponse(NOT_FOUND, status_code=404)
    messages, has_more, mode = found
    return {
        "messages": messages,
        "has_more": has_more,
        # pass this as `after` on the next call
        "next_after": messages[-1]["id"] if messages else int(after),
        # new field: the mode the customer's next message meets (bot, waiting_human, human)
        "mode": mode,
    }


class RatingRequest(BaseModel):
    visitor_id: UUID
    # null takes the rating back
    rating: Literal["up", "down"] | None


@app.put("/chat/{session_id}/messages/{message_id}/rating")
@limiter.limit(RATING_RATE_LIMIT)
def rate_reply(request: Request, session_id: str, message_id: str, body: RatingRequest):
    """The customer's thumbs up or down on one bot reply (one per reply, changeable).
    Like GET .../messages, only the conversation's own visitor can rate it, and every
    other case (unknown session, someone else's message, a customer or team message,
    a malformed id) is the same 404."""
    session = _uuid(session_id)
    if session is None or not (message_id.isascii() and message_id.isdigit()):
        return JSONResponse(NOT_FOUND, status_code=404)
    try:
        stored = rate_message(session, body.visitor_id, int(message_id), body.rating)
    except Exception as e:
        return JSONResponse(
            {"detail": f"could not save the rating: {type(e).__name__}"}, status_code=500
        )
    if stored is NOT_RATABLE:
        return JSONResponse(NOT_FOUND, status_code=404)
    return {"message_id": int(message_id), "rating": stored}
