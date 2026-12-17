"""The weekly report."""
from datetime import date

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.admin.common import DetailErrorRoute, _error
from app.services import reports

router = APIRouter(route_class=DetailErrorRoute)

_REPORT_ERROR_STATUS = {"invalid": 422, "exists": 409}


class WeeklyReportRequest(BaseModel):
    week_start: date | None = None
    replace: bool = False


# Plain def: the gaps are grouped with the embedding model inside the request.
@router.post("/reports/weekly")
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


@router.get("/reports")
def list_reports():
    """Saved reports, newest week first. The first call after a week ends makes that
    week's report (app/reports.py: the automatic weekly report)."""
    try:
        reports.ensure_last_week()
        return {"reports": reports.list_reports()}
    except Exception as e:
        return _error(500, f"could not list the reports: {type(e).__name__}: {e}")


@router.get("/reports/{report_id}")
def report_detail(report_id: str):
    not_found = _error(404, f"report {report_id} not found")
    if not (report_id.isascii() and report_id.isdigit()):
        return not_found
    try:
        found = reports.get_report(int(report_id))
    except Exception as e:
        return _error(500, f"could not read the report: {type(e).__name__}: {e}")
    return found if found is not None else not_found
