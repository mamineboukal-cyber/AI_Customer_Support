"""Weekly summary: how last week went compared with the week before, and what to add to
the knowledge base.

A report holds, for one finished week:
- the week in numbers next to the previous week, with the trend: conversations,
  handoffs and the satisfaction rate (thumbs up out of all the ratings customers gave
  the bot's replies that week);
- the top 3 knowledge gaps of the week, the same gaps as the Knowledge gaps page
  (app/services/knowledge_gaps.py) but for that week only, each with what to do about it. A
  handoff alone is not a gap there, so it is not here either: handoffs are counted in
  the week's numbers;
- what improved: the gaps of the previous week that no customer ran into again this
  week, saying when the team saved an answer for them.
Everything is counted by plain code; no model is called.

It is made automatically: the dashboard's list of reports (GET /admin/reports) makes
the report of the last finished week the first time it is asked after Monday 00:00,
and opening a report saved in the older format rebuilds it. Making a report on first
view is the usual choice for a summary of a period that is over: it needs no
scheduler process, never runs twice (one row per week, week_start is unique) and still
appears after a weekend when the server was down. A cron job can make it ahead of time
with `python -m app.cli.admin report`.

A week is Monday 00:00 to the next Monday 00:00 in DASHBOARD_TIME_ZONE (the same zone
as GET /admin/stats); Postgres does the time-zone arithmetic, so clock changes are
handled there.
"""
from datetime import date, timedelta

from psycopg.types.json import Jsonb

from app.core.db import connect
from app.services import knowledge_gaps
from app.services.dashboard import DASHBOARD_TIME_ZONE

# the shape and rules of reports.data; older rows are rebuilt when opened
# (3: a handoff alone is no longer a knowledge gap)
VERSION = 3
TOP_GAPS = 3
MAX_IMPROVED = 5
QUESTIONS_PER_GAP = 3
REPORT_ID_MAX = 2**63 - 1  # reports.id is a bigint

# What a gap asks of the team (the dashboard words it):
# answer_inquiry: customers wait for an answer; save it to the knowledge base.
# fix_document: customers rated the bot's answer down; correct the document.
# (Up to version 2 a handoff alone was a gap, with "add_document"; reports of that
# version are rebuilt when opened, so it is never shown any more.)
SUGGESTIONS = ("answer_inquiry", "fix_document")
# fewer handoffs is better, a higher satisfaction rate is better
BETTER_WHEN = {"conversations": None, "handoffs": "down", "satisfaction": "up"}


class ReportError(Exception):
    """Nothing was saved. reason: invalid (422), exists (409)."""

    def __init__(self, message, reason, week_start=None):
        super().__init__(message)
        self.reason = reason
        self.week_start = week_start


# --- the week ---------------------------------------------------------------------

def last_full_week(conn) -> date:
    """The Monday of the last finished week, in DASHBOARD_TIME_ZONE."""
    today = conn.execute(
        "SELECT (now() AT TIME ZONE %s)::date", (DASHBOARD_TIME_ZONE,)
    ).fetchone()[0]
    return today - timedelta(days=today.weekday() + 7)


def _check_week(conn, week_start: date):
    if week_start.weekday() != 0:
        raise ReportError(f"week_start must be a Monday, {week_start} is not", "invalid")
    if week_start > last_full_week(conn):
        raise ReportError(f"the week of {week_start} is not over yet", "invalid")


_BOUNDS = """
    WITH bounds AS (
        SELECT (%(start)s::date)::timestamp AT TIME ZONE %(tz)s AS start,
               (%(start)s::date + 7)::timestamp AT TIME ZONE %(tz)s AS stop
    )
"""


def _bounds(conn, week_start):
    return conn.execute(_BOUNDS + "SELECT start, stop FROM bounds",
                        {"start": week_start, "tz": DASHBOARD_TIME_ZONE}).fetchone()


# --- the numbers ------------------------------------------------------------------

def _week_numbers(conn, week_start):
    """{conversations, messages, handoffs, errors, inquiries, ratings_up, ratings_down,
    satisfaction}. A rating counts in the week it was given; satisfaction is the share
    of thumbs up (0 to 1), None when nobody rated."""
    params = {"start": week_start, "tz": DASHBOARD_TIME_ZONE}
    conversations, messages, handoffs, errors = conn.execute(
        _BOUNDS + """
        , week AS (
            SELECT m.* FROM messages m, bounds b
            WHERE m.created_at >= b.start AND m.created_at < b.stop
        )
        SELECT count(DISTINCT conversation_id),
               count(*),
               count(*) FILTER (WHERE role = 'assistant' AND reply_kind = 'handoff'),
               count(*) FILTER (WHERE role = 'assistant' AND reply_kind = 'error')
        FROM week
        """, params).fetchone()
    up, down = conn.execute(
        _BOUNDS + """
        SELECT count(*) FILTER (WHERE m.rating = 1), count(*) FILTER (WHERE m.rating = -1)
        FROM messages m, bounds b
        WHERE m.rated_at >= b.start AND m.rated_at < b.stop
        """, params).fetchone()
    inquiries = conn.execute(
        _BOUNDS + """
        SELECT count(*) FROM admin_inquiries i, bounds b
        WHERE i.created_at >= b.start AND i.created_at < b.stop
        """, params).fetchone()[0]
    return {
        "conversations": conversations,
        "messages": messages,
        "handoffs": handoffs,
        "errors": errors,
        "inquiries": inquiries,
        "ratings_up": up,
        "ratings_down": down,
        "satisfaction": round(up / (up + down), 4) if up + down else None,
    }


def _inquiries_per_day(conn, week_start):
    per_day = dict(conn.execute(
        _BOUNDS + """
        SELECT (i.created_at AT TIME ZONE %(tz)s)::date, count(*)
        FROM admin_inquiries i, bounds b
        WHERE i.created_at >= b.start AND i.created_at < b.stop
        GROUP BY 1
        """,
        {"start": week_start, "tz": DASHBOARD_TIME_ZONE},
    ).fetchall())
    days = [week_start + timedelta(days=k) for k in range(7)]
    return [{"date": d.isoformat(), "inquiries": per_day.get(d, 0)} for d in days]


def compare(this_week, previous_week):
    """[{metric, this_week, previous_week, change, trend, better}] for BETTER_WHEN.
    trend: "up", "down", "same", or None when a week has no value (no ratings).
    better: whether the change is good news (None for conversations, or no change)."""
    rows = []
    for metric, good in BETTER_WHEN.items():
        now, before = this_week[metric], previous_week[metric]
        if now is None or before is None:
            change = trend = better = None
        else:
            change = round(now - before, 4)
            trend = "up" if change > 0 else "down" if change < 0 else "same"
            better = None if good is None or trend == "same" else trend == good
        rows.append({"metric": metric, "this_week": now, "previous_week": before,
                     "change": change, "trend": trend, "better": better})
    return rows


# --- the gaps ---------------------------------------------------------------------

def suggestion(gaps):
    """What the team can do about a group of gaps (one of SUGGESTIONS)."""
    reasons = {r for g in gaps for r in g["reasons"]}
    # every gap has an inquiry or a thumbs down (a handoff alone is not a gap)
    return "answer_inquiry" if "inquiry" in reasons else "fix_document"


def _gap_item(group):
    s = knowledge_gaps.summary(group)
    return {
        "topic": s["topic"],
        "count": s["count"],
        "reasons": s["reasons"],
        "conversations": s["conversations"],
        "ledger_ids": s["ledger_ids"],
        "questions": [q["text"] for q in s["questions"][:QUESTIONS_PER_GAP]],
        "suggestion": suggestion(group),
    }


def week_gaps(this_week, previous_week, embed=None):
    """(top gaps, improved, grouping) from the gaps of the two weeks (gap dicts of
    knowledge_gaps.gap_rows with include_saved, each with "week": "this" or
    "previous").

    Both weeks are grouped together, so a gap of last week and a gap of this week about
    the same thing land in one group. Top gaps: the groups with open gaps this week (not
    answered and saved since), most frequent first. Improved: the groups with gaps last
    week and no open gap this week; saved_answer says the team saved an answer for one
    of its questions."""
    groups, grouping = knowledge_gaps.group(previous_week + this_week, embed)
    top, improved = [], []
    for group in groups:
        open_now = [g for g in group if g["week"] == "this" and not g["saved"]]
        before = [g for g in group if g["week"] == "previous"]
        if open_now:
            top.append(_gap_item(open_now))
        elif before:
            item = knowledge_gaps.summary(before)
            improved.append({
                "topic": item["topic"],
                "previous_count": item["count"],
                "saved_answer": any(g["saved"] for g in group),
            })
    top.sort(key=lambda g: (-g["count"], -g["conversations"], g["topic"]))
    improved.sort(key=lambda g: (-g["previous_count"], g["topic"]))
    return top[:TOP_GAPS], improved[:MAX_IMPROVED], grouping


def _gaps_of(conn, week_start, label):
    start, stop = _bounds(conn, week_start)
    rows = knowledge_gaps.gap_rows(start=start, stop=stop, include_saved=True)
    return [{**g, "week": label} for g in rows]


# --- the report -------------------------------------------------------------------

def _data(week_start, embed=None):
    previous_start = week_start - timedelta(days=7)
    with connect() as conn:
        this_week = _week_numbers(conn, week_start)
        previous_week = _week_numbers(conn, previous_start)
        per_day = _inquiries_per_day(conn, week_start)
        gaps_now = _gaps_of(conn, week_start, "this")
        gaps_before = _gaps_of(conn, previous_start, "previous")
    top, improved, grouping = week_gaps(gaps_now, gaps_before, embed)
    return {
        "version": VERSION,
        "week_start": week_start.isoformat(),
        "week_end": (week_start + timedelta(days=6)).isoformat(),
        "previous_week_start": previous_start.isoformat(),
        "time_zone": DASHBOARD_TIME_ZONE,
        "totals": this_week,
        "previous_totals": previous_week,
        "comparison": compare(this_week, previous_week),
        "inquiries_per_day": per_day,
        "top_gaps": top,
        "improved": improved,
        "gaps_total": sum(1 for g in gaps_now if not g["saved"]),
        "grouping": grouping,
    }


_SAVE = ("INSERT INTO reports (week_start, week_end, data) VALUES (%s, %s, %s) "
         "ON CONFLICT (week_start) DO UPDATE SET week_end = EXCLUDED.week_end, "
         "  data = EXCLUDED.data, created_at = now() ")


def build_weekly_report(week_start: date | None = None, replace: bool = False,
                        embed=None) -> dict:
    """Build and save the report of one week (default: the last full week). Without
    replace, a week that has a report in the current format is refused; one in an
    older format is rebuilt. Raises ReportError; then nothing was saved."""
    with connect() as conn:
        if week_start is None:
            week_start = last_full_week(conn)
        _check_week(conn, week_start)
        current = conn.execute(
            "SELECT 1 FROM reports WHERE week_start = %s AND data->>'version' = %s",
            (week_start, str(VERSION))).fetchone()
    if current and not replace:
        raise ReportError(f"a report for the week of {week_start} already exists", "exists",
                          week_start)
    data = _data(week_start, embed)
    params = [week_start, week_start + timedelta(days=6), Jsonb(data)]
    sql = _SAVE
    if not replace:
        # another request may have saved this week in the meantime: keep that one
        sql += "WHERE reports.data->>'version' IS DISTINCT FROM %s "
        params.append(str(VERSION))
    with connect() as conn:
        row = conn.execute(sql + "RETURNING id, created_at", params).fetchone()
    if row is None:
        raise ReportError(f"a report for the week of {week_start} already exists", "exists",
                          week_start)
    return {"id": row[0], "created_at": row[1], **data}


def ensure_last_week(embed=None):
    """Make the report of the last finished week if it is missing or in an older
    format (the automatic weekly report). Returns the new report, or None."""
    try:
        return build_weekly_report(embed=embed)
    except ReportError as e:
        if e.reason == "exists":  # made already, by an earlier view or another request
            return None
        raise


def list_reports() -> list[dict]:
    """Saved reports, newest week first, with the figures the list shows (None for a
    report in an older format, rebuilt when opened)."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, week_start, week_end, created_at, "
            "       coalesce(data->>'version' = %s, false), "
            "       (data->'totals'->>'conversations')::int, "
            "       (data->'totals'->>'handoffs')::int, "
            "       (data->'totals'->>'satisfaction')::float, "
            "       data->'top_gaps'->0->>'topic' "
            "FROM reports ORDER BY week_start DESC, id DESC", (str(VERSION),)
        ).fetchall()
    keys = ("id", "week_start", "week_end", "created_at", "current", "conversations",
            "handoffs", "satisfaction", "top_gap")
    found = []
    for row in rows:
        item = dict(zip(keys, row, strict=True))
        if not item.pop("current"):
            item.update(conversations=None, handoffs=None, satisfaction=None, top_gap=None)
        found.append(item)
    return found


def get_report(report_id: int, embed=None):
    """One report; a report saved in an older format is rebuilt first (same id)."""
    if not 0 < report_id <= REPORT_ID_MAX:
        return None
    with connect() as conn:
        row = conn.execute(
            "SELECT id, created_at, week_start, data FROM reports WHERE id = %s", (report_id,)
        ).fetchone()
    if row is None:
        return None
    report_id, created_at, week_start, data = row
    if data.get("version") != VERSION:
        return build_weekly_report(week_start, replace=True, embed=embed)
    return {"id": report_id, "created_at": created_at, **data}
