"""Saved answers: admin answers kept as knowledge (app/services/saved_answers.py)."""
from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.api.admin.common import DetailErrorRoute, _error, _ledger_id, _not_found
from app.services import saved_answers

router = APIRouter(route_class=DetailErrorRoute)

class SavedAnswerRequest(BaseModel):
    text: str


_SAVED_ERROR_STATUS = {"empty": 400, "too_long": 400, "not_found": 404}


def _saved_error(e: saved_answers.SavedAnswerError) -> JSONResponse:
    return _error(_SAVED_ERROR_STATUS.get(e.reason, 400), str(e))


@router.get("")
def list_saved_answers():
    """Every saved answer (question, answer, when it was last saved), newest first."""
    try:
        return {"answers": saved_answers.list_saved()}
    except Exception as e:
        return _error(500, f"could not list the saved answers: {type(e).__name__}: {e}")


@router.put("/{ledger_id}")
def edit_saved_answer(ledger_id: str, body: SavedAnswerRequest):
    """Replace the text of a saved answer; its search chunk is embedded again."""
    number = _ledger_id(ledger_id)
    if number is None:
        return _not_found(ledger_id)
    try:
        return saved_answers.edit_saved(number, body.text)
    except saved_answers.SavedAnswerError as e:
        return _saved_error(e)
    except Exception as e:
        return _error(500, f"could not edit the saved answer: {type(e).__name__}: {e}")


@router.delete("/{ledger_id}", status_code=204)
def remove_saved_answer(ledger_id: str):
    """Remove a saved answer: its search chunk is deleted, the text cleared, and the
    question goes back to 'reviewed'."""
    number = _ledger_id(ledger_id)
    if number is None:
        return _not_found(ledger_id)
    try:
        saved_answers.remove_saved(number)
    except saved_answers.SavedAnswerError as e:
        return _saved_error(e)
    except Exception as e:
        return _error(500, f"could not remove the saved answer: {type(e).__name__}: {e}")
    return Response(status_code=204)
