"""Weekly report: which topics customers asked about that the bot could not answer.

The model only GROUPS the week's ledger topics into themes (one call, topics and ids
in, theme names and ids out). Plain code does all the counting, and validates the
grouping: every question id ends up in exactly one group, invented ids are dropped,
forgotten ones go to "Other", theme names are trimmed and cut. Any number the model
writes is ignored.

A week is Monday 00:00 to the next Monday 00:00 in DASHBOARD_TIME_ZONE (the same zone
as GET /admin/stats); Postgres does the time-zone arithmetic, so clock changes are
handled there. One report per week (reports.week_start is unique).
"""
import json
from datetime import date, timedelta

from google.genai import types
from psycopg.types.json import Jsonb

from app.admin_data import DASHBOARD_TIME_ZONE
from app.rag.memory import _connect

OTHER = "Other"
THEME_MAX_CHARS = 60
REPORT_ID_MAX = 2**63 - 1  # reports.id is a bigint

GROUPING_INSTRUCTION = """You group customer questions for the weekly report of MoroccoTech, an electronics store in Morocco.
You get a list of short topics that customers asked about and the bot could not answer, each with an id.
Group topics that are about the same thing into themes. Give each theme a short, clear English name (a few words).
Every id must be in exactly one theme. Use only the ids you were given. Do not count anything.
"""

GROUPING_CONFIG = types.GenerateContentConfig(
    system_instruction=GROUPING_INSTRUCTION,
    response_mime_type="application/json",
    response_schema=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "groups": types.Schema(
                type=types.Type.ARRAY,
                items=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "theme": types.Schema(type=types.Type.STRING),
                        "question_ids": types.Schema(
                            type=types.Type.ARRAY, items=types.Schema(type=types.Type.INTEGER)
                        ),
                    },
                    required=["theme", "question_ids"],
                ),
            )
        },
        required=["groups"],
    ),
)


class ReportError(Exception):
    """Nothing was saved. reason: invalid (422), exists (409), model (502)."""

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


# --- what code counts -------------------------------------------------------------

def _week_questions(conn, week_start):
    """Ledger questions with at least one inquiry raised that week:
    [{id, topic, inquiries, waiting_conversations: set}]"""
    rows = conn.execute(
        _BOUNDS + """
        SELECT q.id, q.question, count(i.id),
               array_agg(DISTINCT i.conversation_id) FILTER (WHERE i.status = 'waiting')
        FROM admin_inquiries i
        JOIN unanswered_questions q ON q.id = i.unanswered_question_id, bounds b
        WHERE i.created_at >= b.start AND i.created_at < b.stop
        GROUP BY q.id ORDER BY q.id
        """,
        {"start": week_start, "tz": DASHBOARD_TIME_ZONE},
    ).fetchall()
    return [
        {"id": qid, "topic": topic, "inquiries": n, "waiting": set(waiting or ())}
        for qid, topic, n, waiting in rows
    ]


def _week_activity(conn, week_start):
    totals = conn.execute(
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
        """,
        {"start": week_start, "tz": DASHBOARD_TIME_ZONE},
    ).fetchone()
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
    conversations, messages, handoffs, errors = totals
    return {
        "conversations": conversations,
        "messages": messages,
        "handoffs": handoffs,
        "errors": errors,
    }, [{"date": d.isoformat(), "inquiries": per_day.get(d, 0)} for d in days]


# --- the model's grouping, validated ----------------------------------------------

def ask_model_for_groups(questions):
    """One model call: the topics with their ids. Returns the raw text."""
    from app.rag import answer as rag  # loads the search model: only when needed

    lines = "\n".join(f"{q['id']}: {q['topic']}" for q in questions)
    response = rag._generate(
        [rag._text_content("user", f"Topics (id: topic):\n{lines}")], GROUPING_CONFIG
    )
    return response.text


def _theme(raw):
    name = " ".join(raw.split()) if isinstance(raw, str) else ""
    return name[:THEME_MAX_CHARS].rstrip() or OTHER


def validate_grouping(text, known_ids):
    """{theme: [ids]} from the model's JSON. Every known id is in exactly one theme:
    unknown ids and repeats are dropped (the first theme wins), forgotten ones go to
    OTHER, themes with the same name (ignoring case) are merged, empty ones removed.
    Raises ValueError when the answer is unusable: not JSON, not the expected shape,
    or not a single known id placed in a theme."""
    try:
        data = json.loads(text or "")
    except (json.JSONDecodeError, TypeError) as e:
        raise ValueError(f"the model did not return JSON: {str(text)[:200]!r}") from e
    groups = data.get("groups") if isinstance(data, dict) else None
    if not isinstance(groups, list):
        raise ValueError("the model's JSON has no list of groups")

    known = set(known_ids)
    placed, themes, names = set(), {}, {}
    for group in groups:
        if not isinstance(group, dict):
            continue
        ids = group.get("question_ids")
        if not isinstance(ids, list):
            continue
        theme = _theme(group.get("theme"))
        key = theme.casefold()
        for qid in ids:
            # bool is an int in Python: true/false are not ids
            if isinstance(qid, bool) or not isinstance(qid, int):
                continue
            if qid in known and qid not in placed:
                placed.add(qid)
                names.setdefault(key, theme)
                themes.setdefault(key, []).append(qid)
    if not placed:
        raise ValueError("the model placed none of the questions in a theme")
    forgotten = [qid for qid in known_ids if qid not in placed]
    if forgotten:
        names.setdefault(OTHER.casefold(), OTHER)
        themes.setdefault(OTHER.casefold(), []).extend(forgotten)
    return {names[k]: ids for k, ids in themes.items()}


def _groups(grouping, questions):
    by_id = {q["id"]: q for q in questions}
    groups = []
    for theme, ids in grouping.items():
        members = [by_id[qid] for qid in sorted(ids)]
        waiting = set().union(*(q["waiting"] for q in members))
        groups.append({
            "theme": theme,
            "questions": len(members),
            "inquiries": sum(q["inquiries"] for q in members),
            "customers_waiting": len(waiting),
            "items": [{"id": q["id"], "topic": q["topic"], "inquiries": q["inquiries"]}
                      for q in members],
        })
    # most asked first; "Other" always last
    groups.sort(key=lambda g: (g["theme"] == OTHER, -g["inquiries"], g["theme"].casefold()))
    return groups


# --- the report -------------------------------------------------------------------

def build_weekly_report(week_start: date | None = None, replace: bool = False) -> dict:
    """Build and save the report of one week (default: the last full week).
    Raises ReportError; then nothing was saved."""
    with _connect() as conn:
        if week_start is None:
            week_start = last_full_week(conn)
        _check_week(conn, week_start)
        exists = conn.execute(
            "SELECT 1 FROM reports WHERE week_start = %s", (week_start,)
        ).fetchone()
        if exists and not replace:
            raise ReportError(f"a report for the week of {week_start} already exists", "exists", week_start)
        questions = _week_questions(conn, week_start)
        totals, per_day = _week_activity(conn, week_start)

    groups = []
    if questions:  # an empty week needs no model
        try:
            grouping = validate_grouping(ask_model_for_groups(questions),
                                         [q["id"] for q in questions])
        except Exception as e:
            raise ReportError(f"could not group the topics: {type(e).__name__}: {e}", "model") from e
        groups = _groups(grouping, questions)

    week_end = week_start + timedelta(days=6)
    data = {
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "time_zone": DASHBOARD_TIME_ZONE,
        "totals": {
            **totals,
            "inquiries": sum(q["inquiries"] for q in questions),
            "questions": len(questions),
            "customers_waiting": len(set().union(*(q["waiting"] for q in questions))),
        },
        "inquiries_per_day": per_day,
        "groups": groups,
    }
    with _connect() as conn:
        if replace:
            row = conn.execute(
                "INSERT INTO reports (week_start, week_end, data) VALUES (%s, %s, %s) "
                "ON CONFLICT (week_start) DO UPDATE SET week_end = EXCLUDED.week_end, "
                "  data = EXCLUDED.data, created_at = now() "
                "RETURNING id, created_at",
                (week_start, week_end, Jsonb(data)),
            ).fetchone()
        else:
            row = conn.execute(
                "INSERT INTO reports (week_start, week_end, data) VALUES (%s, %s, %s) "
                "ON CONFLICT (week_start) DO NOTHING RETURNING id, created_at",
                (week_start, week_end, Jsonb(data)),
            ).fetchone()
            if row is None:  # another run saved this week in the meantime
                raise ReportError(
                    f"a report for the week of {week_start} already exists", "exists",
                    week_start)
    return {"id": row[0], "created_at": row[1], **data}


def list_weeks(count: int = 12) -> list[dict]:
    """The last `count` full weeks, newest first, with the id of the stored report
    (the newest one if several) or None."""
    with _connect() as conn:
        newest = last_full_week(conn)
        starts = [newest - timedelta(days=7 * i) for i in range(count)]
        rows = conn.execute(
            "SELECT week_start, max(id) FROM reports WHERE week_start = ANY(%s) "
            "GROUP BY week_start", (starts,)
        ).fetchall()
    ids = dict(rows)
    return [{"week_start": s.isoformat(), "week_end": (s + timedelta(days=6)).isoformat(),
             "has_report": s in ids, "report_id": ids.get(s)} for s in starts]


def list_reports() -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, week_start, week_end, created_at, "
            "       jsonb_array_length(data->'groups'), (data->'totals'->>'inquiries')::int "
            "FROM reports ORDER BY week_start DESC, id DESC"
        ).fetchall()
    keys = ("id", "week_start", "week_end", "created_at", "groups", "inquiries")
    return [dict(zip(keys, row, strict=False)) for row in rows]


def get_report(report_id: int):
    if not 0 < report_id <= REPORT_ID_MAX:
        return None
    with _connect() as conn:
        row = conn.execute(
            "SELECT id, created_at, data FROM reports WHERE id = %s", (report_id,)
        ).fetchone()
    if row is None:
        return None
    return {"id": row[0], "created_at": row[1], **row[2]}
