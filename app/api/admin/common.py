"""What the admin route modules share: error bodies and ledger ids."""
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from app.services import admin_answers


def _error(status: int, detail: str, **extra) -> JSONResponse:
    return JSONResponse({"detail": detail, **extra}, status_code=status)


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


def _ledger_id(raw: str) -> int | None:
    """The id from the path, or None when it cannot be a ledger id (then: 404)."""
    if raw.isascii() and raw.isdigit() and 0 < int(raw) <= admin_answers.LEDGER_ID_MAX:
        return int(raw)
    return None


def _not_found(raw: str) -> JSONResponse:
    return _error(404, f"ledger question {raw} does not exist")
