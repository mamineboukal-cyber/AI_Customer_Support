"""Admin HTTP routes, mounted by app/main.py under /admin.

Kept out of main.py so they can move to a separate service later.
main.py mounts them behind app.core.auth.require_admin: every route needs the admin's token.
"""
from dataclasses import asdict
from datetime import date

from fastapi import APIRouter, Body, File, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel

from app.agent import admin_reply
from app.ingestion.upload import MAX_UPLOAD_BYTES, UploadError, save_and_ingest
from app.services import (
    admin_answers,
    admin_conversations,
    dashboard,
    handoff,
    knowledge_gaps,
    reports,
    saved_answers,
    settings,
)

# Room for the multipart boundaries and part headers around the file itself; the
# exact 10 MB limit on the file is enforced again while it is copied.
MULTIPART_SLACK = 64 * 1024
MAX_REQUEST_BYTES = MAX_UPLOAD_BYTES + MULTIPART_SLACK
NO_FILE = "no file: send the PDF in a form field named 'file'"


def _error(status: int, detail: str, **extra) -> JSONResponse:
    return JSONResponse({"detail": detail, **extra}, status_code=status)


class SizeLimitedRoute(APIRoute):
    """Checks Content-Length BEFORE FastAPI reads and parses the body, so an oversized
    upload is refused without being received. (Dependencies run too late for this:
    FastAPI parses the form before it solves them.)"""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def limited(request: Request):
            length = request.headers.get("content-length")
            if length is None:
                return _error(411, "Content-Length header required")
            if not length.isdigit():
                return _error(400, "invalid Content-Length header")
            if int(length) > MAX_REQUEST_BYTES:
                return _error(413, f"file too large: the limit is {MAX_UPLOAD_BYTES // (1024 * 1024)} MB")
            try:
                return await handler(request)
            except RequestValidationError:
                # The only field is "file": it was a text field, or a file part with an
                # empty file name (the multipart parser does not treat those as files).
                # FastAPI's own 422 would echo the whole field back.
                return _error(400, NO_FILE)

        return limited


router = APIRouter()


# Plain def: ingestion blocks (embedding, database), so FastAPI runs it in a worker thread.
def upload(file: UploadFile | None = File(None, description="one PDF, at most 10 MB")):
    """Save one PDF in data/inbox, ingest it, move it to data/processed. Same file name = same document."""
    if file is None:
        return _error(400, NO_FILE)
    try:
        result = save_and_ingest(file.file, file.filename)
    except UploadError as e:
        return _error(e.status, e.detail)
    return asdict(result)


router.add_api_route(
    "/upload", upload, methods=["POST"], route_class_override=SizeLimitedRoute
)


# Plain defs below too: they query the database, so FastAPI runs them in a worker thread.
@router.get("/stats")
def stats():
    """Numbers for the dashboard home page; "today" is the Africa/Casablanca day."""
    try:
        return dashboard.stats()
    except Exception as e:
        return _error(500, f"could not read the statistics: {type(e).__name__}: {e}")


@router.get("/documents")
def documents():
    """The knowledge base documents, most recently added or updated first."""
    try:
        return {"documents": dashboard.list_documents()}
    except Exception as e:
        return _error(500, f"could not list the documents: {type(e).__name__}: {e}")


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: str):
    """Delete the document and its chunks. The file in data/processed is kept."""
    # A str, not an int: a malformed id must answer {"detail": "..."} like the other
    # errors, not FastAPI's 422 list. An id that is not a number cannot exist.
    not_found = _error(404, f"document {document_id} not found")
    if not (document_id.isascii() and document_id.isdigit()):
        return not_found
    try:
        deleted = dashboard.delete_document(int(document_id))
    except Exception as e:
        return _error(500, f"could not delete the document: {type(e).__name__}: {e}")
    if not deleted:
        return not_found
    return Response(status_code=204)


# --- inquiries: the same answer path as `python -m app.admin` (app.services.admin_answers) ---

class DetailErrorRoute(APIRoute):
    """FastAPI answers a malformed body or query with a 422 whose detail is a list;
    these routes answer {"detail": "..."} like every other admin error."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def with_detail(request: Request):
            try:
                return await handler(request)
            except RequestValidationError as e:
                first = e.errors()[0] if e.errors() else {}
                where = ".".join(str(part) for part in first.get("loc", ()) if part != "body")
                message = first.get("msg", "invalid request")
                return _error(422, f"invalid request: {where}: {message}" if where else f"invalid request: {message}")

        return with_detail


inquiries = APIRouter(route_class=DetailErrorRoute)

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


def _ledger_id(raw: str) -> int | None:
    """The id from the path, or None when it cannot be a ledger id (then: 404)."""
    if raw.isascii() and raw.isdigit() and 0 < int(raw) <= admin_answers.LEDGER_ID_MAX:
        return int(raw)
    return None


def _not_found(raw: str) -> JSONResponse:
    return _error(404, f"ledger question {raw} does not exist")


class AnswerRequest(BaseModel):
    text: str
    # also keep the answer as knowledge the bot finds for later customers
    save_to_knowledge: bool = False


class StatusRequest(BaseModel):
    status: str


@inquiries.get("")
def list_inquiries(status: str = "waiting"):
    """Ledger questions, most urgent first: status=waiting (default) only those with a
    waiting conversation, status=all every one."""
    if status not in ("waiting", "all"):
        return _error(400, "status must be waiting or all")
    try:
        return {"status": status, "questions": admin_answers.list_questions(status == "all")}
    except Exception as e:
        return _error(500, f"could not list the inquiries: {type(e).__name__}: {e}")


@inquiries.get("/{ledger_id}")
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
@inquiries.post("/{ledger_id}/answer")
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


@inquiries.patch("/{ledger_id}")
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


@inquiries.post("/{ledger_id}/requeue")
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


router.include_router(inquiries, prefix="/inquiries")


# --- saved answers: admin answers kept as knowledge (app.services.saved_answers) ---

saved = APIRouter(route_class=DetailErrorRoute)

class SavedAnswerRequest(BaseModel):
    text: str


_SAVED_ERROR_STATUS = {"empty": 400, "too_long": 400, "not_found": 404}


def _saved_error(e: saved_answers.SavedAnswerError) -> JSONResponse:
    return _error(_SAVED_ERROR_STATUS.get(e.reason, 400), str(e))


@saved.get("")
def list_saved_answers():
    """Every saved answer (question, answer, when it was last saved), newest first."""
    try:
        return {"answers": saved_answers.list_saved()}
    except Exception as e:
        return _error(500, f"could not list the saved answers: {type(e).__name__}: {e}")


@saved.put("/{ledger_id}")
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


@saved.delete("/{ledger_id}", status_code=204)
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


router.include_router(saved, prefix="/saved-answers")


# --- visitors and conversations (the team's message and return-to-bot write) ---

conversations = APIRouter(route_class=DetailErrorRoute)


@conversations.get("/visitors")
def list_visitors(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    """One entry per visitor, most recently active first. Conversations without a
    visitor are one entry whose id is null."""
    try:
        return admin_conversations.list_visitors(limit, offset)
    except Exception as e:
        return _error(500, f"could not list the visitors: {type(e).__name__}: {e}")


@conversations.get("/visitors/{visitor_id}/conversations")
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


@conversations.get("/conversations/{conversation_id}")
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


@conversations.get("/conversations")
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


@conversations.post("/conversations/{conversation_id}/messages")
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


@conversations.post("/conversations/{conversation_id}/return-to-bot")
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


@conversations.post("/conversations/{conversation_id}/inquiries/{inquiry_id}/mark-answered")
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


router.include_router(conversations)


# --- knowledge gaps: what the bot could not answer, grouped by topic ---

gaps_router = APIRouter(route_class=DetailErrorRoute)


@gaps_router.get("/knowledge-gaps")
def list_knowledge_gaps(days: int = Query(knowledge_gaps.DEFAULT_DAYS, ge=1, le=365)):
    """Customer questions of the last `days` days that raised an inquiry still missing
    from the knowledge base, were handed off, or got a thumbs down, grouped by topic,
    most frequent first (app/knowledge_gaps.py)."""
    try:
        return knowledge_gaps.knowledge_gaps(days)
    except Exception as e:
        return _error(500, f"could not read the knowledge gaps: {type(e).__name__}: {e}")


router.include_router(gaps_router)


# --- settings: chat page texts ("ui") and store facts for the bot ("store") ---

settings_router = APIRouter(route_class=DetailErrorRoute)


@settings_router.get("/settings")
def list_settings():
    """Every setting with its value, kind and updated_at."""
    try:
        return {"settings": settings.list_settings()}
    except Exception as e:
        return _error(500, f"could not read the settings: {type(e).__name__}: {e}")


@settings_router.patch("/settings")
def update_settings(body: object = Body(..., examples=[{"support_hours": "Every day, 10:00-20:00"}])):
    """{"key": "new value", ...}: every change or none, in one transaction. Values are
    trimmed; unknown keys, empty or too long values are refused (422)."""
    try:
        return {"settings": settings.update_settings(body)}
    except settings.SettingsError as e:
        return _error(422, str(e), errors=e.errors)
    except Exception as e:
        return _error(500, f"could not save the settings: {type(e).__name__}: {e}")


router.include_router(settings_router)


# --- weekly report ---

reports_router = APIRouter(route_class=DetailErrorRoute)

_REPORT_ERROR_STATUS = {"invalid": 422, "exists": 409}


class WeeklyReportRequest(BaseModel):
    week_start: date | None = None
    replace: bool = False


# Plain def: the gaps are grouped with the embedding model inside the request.
@reports_router.post("/reports/weekly")
def weekly_report(body: WeeklyReportRequest | None = None):
    """Build and save the report of one week (default: the last full week, Monday to
    Sunday in Africa/Casablanca), for an older week or to rebuild one. 409 if it exists
    and replace is false. The last finished week's report is also made automatically
    (GET /reports)."""
    body = body or WeeklyReportRequest()
    try:
        return reports.build_weekly_report(body.week_start, body.replace)
    except reports.ReportError as e:
        extra = {"week_start": e.week_start.isoformat()} if e.reason == "exists" and e.week_start else {}
        return _error(_REPORT_ERROR_STATUS[e.reason], str(e), **extra)
    except Exception as e:
        return _error(500, f"could not build the report: {type(e).__name__}: {e}")


@reports_router.get("/reports")
def list_reports():
    """Saved reports, newest week first. The first call after a week ends makes that
    week's report (app/reports.py: the automatic weekly report)."""
    try:
        reports.ensure_last_week()
        return {"reports": reports.list_reports()}
    except Exception as e:
        return _error(500, f"could not list the reports: {type(e).__name__}: {e}")


@reports_router.get("/reports/{report_id}")
def report_detail(report_id: str):
    not_found = _error(404, f"report {report_id} not found")
    if not (report_id.isascii() and report_id.isdigit()):
        return not_found
    try:
        found = reports.get_report(int(report_id))
    except Exception as e:
        return _error(500, f"could not read the report: {type(e).__name__}: {e}")
    return found if found is not None else not_found


router.include_router(reports_router)
