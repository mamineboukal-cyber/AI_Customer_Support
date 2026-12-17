"""The Inquiries page: the same answer path as `python -m app.cli.admin`
(app/services/admin_answers.py)."""
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.agent import admin_reply
from app.api.admin.common import DetailErrorRoute, _error, _ledger_id, _not_found
from app.services import admin_answers

router = APIRouter(route_class=DetailErrorRoute)

# AdminAnswerError.reason -> HTTP status
_ANSWER_ERROR_STATUS = {
    "empty": 400,
    "invalid": 400,
    "not_found": 404,
    "nothing_waiting": 409,
    "nothing_to_requeue": 409,
    "bad_transition": 409,
}


def _answer_error(e: admin_answers.AdminAnswerError) -> JSONResponse:
    return _error(_ANSWER_ERROR_STATUS.get(e.reason, 400), str(e))


class AnswerRequest(BaseModel):
    text: str
    # also keep the answer as knowledge the bot finds for later customers
    save_to_knowledge: bool = False


class StatusRequest(BaseModel):
    status: str


@router.get("")
def list_inquiries(status: str = "waiting"):
    """Ledger questions, most urgent first: status=waiting (default) only those with a
    waiting conversation, status=all every one."""
    if status not in ("waiting", "all"):
        return _error(400, "status must be waiting or all")
    try:
        return {"status": status, "questions": admin_answers.list_questions(status == "all")}
    except Exception as e:
        return _error(500, f"could not list the inquiries: {type(e).__name__}: {e}")


@router.get("/{ledger_id}")
def inquiry_detail(ledger_id: str):
    """One ledger question with every inquiry under it and their conversations."""
    number = _ledger_id(ledger_id)
    if number is None:
        return _not_found(ledger_id)
    try:
        detail = admin_answers.question_detail(number)
    except Exception as e:
        return _error(500, f"could not read the inquiry: {type(e).__name__}: {e}")
    return detail if detail is not None else _not_found(ledger_id)


# Plain def: one model call per waiting conversation, one after another, inside the request.
@router.post("/{ledger_id}/answer")
def answer(ledger_id: str, body: AnswerRequest):
    """Answer the question for every conversation waiting on it (answer_inquiry, exactly
    like `python -m app.admin answer`). One result per conversation; a model failure is
    that conversation's result, not an error for the whole request."""
    number = _ledger_id(ledger_id)
    if number is None:
        return _not_found(ledger_id)
    try:
        results = admin_reply.answer_inquiry(number, body.text, body.save_to_knowledge)
    except admin_answers.AdminAnswerError as e:
        return _answer_error(e)
    except Exception as e:
        return _error(500, f"could not answer the inquiry: {type(e).__name__}: {e}")
    return {
        "ledger_id": number,
        # true only when the answer was actually saved (an error above saves nothing)
        "saved_to_knowledge": results.saved_to_knowledge,
        # why saving was asked but skipped (the answer does not cover the question,
        # or no reply could be written); null when saved or not asked
        "save_skipped_reason": results.save_skipped_reason,
        "delivered": sum(r.status == "delivered" for r in results),
        "total": len(results),
        "results": [
            {
                "inquiry_id": r.inquiry_id,
                "conversation_id": r.conversation_id,
                "status": r.status,  # delivered | not_covered | failed | skipped
                "delivered": r.status == "delivered",
                "reply": r.reply,
                "reason": r.error,
            }
            for r in results
        ],
    }


@router.patch("/{ledger_id}")
def set_status(ledger_id: str, body: StatusRequest):
    """{"status": "ignored"} ignores the question, {"status": "pending"} brings an
    ignored one back. Its existing inquiries are not changed."""
    number = _ledger_id(ledger_id)
    if number is None:
        return _not_found(ledger_id)
    try:
        return admin_answers.set_question_status(number, body.status)
    except admin_answers.AdminAnswerError as e:
        return _answer_error(e)
    except Exception as e:
        return _error(500, f"could not change the status: {type(e).__name__}: {e}")


@router.post("/{ledger_id}/requeue")
def requeue(ledger_id: str):
    """Retry: put the answered-but-undelivered inquiries back to waiting; then answer
    again with POST /answer. Delivered inquiries are never touched."""
    number = _ledger_id(ledger_id)
    if number is None:
        return _not_found(ledger_id)
    try:
        ids = admin_answers.requeue_undelivered(number)
    except admin_answers.AdminAnswerError as e:
        return _answer_error(e)
    except Exception as e:
        return _error(500, f"could not requeue: {type(e).__name__}: {e}")
    return {"ledger_id": number, "requeued": ids}
