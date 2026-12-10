"""Weekly report (app/reports.py, /admin/reports, python -m app.admin report) on the
throwaway test DB (conftest.py). The model is scripted: no Gemini call."""
import json
from datetime import date, datetime, timedelta, timezone

import psycopg
import pytest
from alembic import command
from fastapi.testclient import TestClient

import app.rag.answer as rag
from app import admin, reports
from app.main import app
from app.reports import OTHER, THEME_MAX_CHARS, validate_grouping

client = TestClient(app)
UTC = timezone.utc
WEEK = date(2026, 11, 23)  # a Monday
PREVIOUS = date(2026, 11, 16)
# Around midday UTC every day is the same day in Casablanca (UTC+0 or UTC+1)
START_UTC = datetime(2026, 11, 23, 0, 0, tzinfo=UTC)


@pytest.fixture
def rdb(memory_db):
    memory_db.execute("TRUNCATE reports RESTART IDENTITY")
    yield memory_db
    memory_db.execute("TRUNCATE reports RESTART IDENTITY")


@pytest.fixture
def model(monkeypatch):
    """model(output): the model's reply text (a dict is sent as JSON, an Exception is
    raised). Returns the list of prompts it received."""
    calls = []

    def script(output):
        def generate(contents, config=None):
            calls.append((" ".join(p.text for c in contents for p in c.parts), config))
            if isinstance(output, Exception):
                raise output
            text = json.dumps(output) if isinstance(output, (dict, list)) else output
            return type("R", (), {"text": text, "function_calls": None})()

        monkeypatch.setattr(rag, "_generate", generate)
        return calls

    return script


def conversation(db, visitor=True):
    v = db.execute("INSERT INTO visitors DEFAULT VALUES RETURNING id").fetchone()[0] if visitor else None
    return db.execute("INSERT INTO conversations (visitor_id) VALUES (%s) RETURNING id", (v,)).fetchone()[0]


def message(db, cid, role, at, kind=None):
    if role == "assistant" and kind is None:
        kind = "normal"
    db.execute("INSERT INTO messages (conversation_id, role, content, reply_kind, created_at) "
               "VALUES (%s, %s, 'x', %s, %s)", (cid, role, kind, at))


def ledger(db, topic, status="pending"):
    return db.execute(
        "INSERT INTO unanswered_questions (question, normalized_question, status) "
        "VALUES (%s, %s, %s) RETURNING id", (topic, topic.lower(), status)).fetchone()[0]


def inquiry(db, qid, at, status="waiting", cid=None):
    cid = cid or conversation(db)
    extra = {"waiting": "", "answered": ", admin_answer = 'a', answered_at = now()",
             "delivered": ", admin_answer = 'a', answered_at = now(), delivered_at = now()"}[status]
    iid = db.execute("INSERT INTO admin_inquiries (unanswered_question_id, conversation_id) "
                     "VALUES (%s, %s) RETURNING id", (qid, cid)).fetchone()[0]
    db.execute(f"UPDATE admin_inquiries SET created_at = %s, status = %s {extra} WHERE id = %s",
               (at, status, iid))
    return cid


def at(day, hour=12):
    """A UTC time on day `day` (0 = Monday) of WEEK, well inside the local day."""
    return START_UTC + timedelta(days=day, hours=hour)


def post(**body):
    return client.post("/admin/reports/weekly", json=body)


@pytest.fixture
def week(rdb):
    """WEEK: loyalty (2 inquiries, both waiting), points (1, delivered), dubai store (1,
    waiting); messages: 2 conversations with a handoff and an error. One inquiry the
    week before and one the week after (never counted)."""
    db = rdb
    q = {t: ledger(db, t) for t in ("loyalty program", "points card", "store in dubai", "old")}
    inquiry(db, q["loyalty program"], at(0))
    inquiry(db, q["loyalty program"], at(2))
    inquiry(db, q["points card"], at(2), status="delivered")
    inquiry(db, q["store in dubai"], at(6))
    inquiry(db, q["old"], at(-1))  # Sunday before: previous week
    inquiry(db, q["loyalty program"], at(7))  # Monday after: next week
    a, b = conversation(db), conversation(db)
    message(db, a, "user", at(0))
    message(db, a, "assistant", at(0, 13), "handoff")
    message(db, b, "user", at(3))
    message(db, b, "assistant", at(3, 13), "error")
    message(db, b, "user", at(8))  # next week
    return q


GOOD = lambda q: {"groups": [
    {"theme": "Loyalty and rewards", "question_ids": [q["loyalty program"], q["points card"]]},
    {"theme": "Physical stores", "question_ids": [q["store in dubai"]]},
]}


# --------------------------------------------------------------------- migration 0009

def test_0009_goes_down_and_up(db, migrate):
    migrate(command.downgrade, "0008_settings")
    assert db.execute("SELECT to_regclass('public.reports')").fetchone() == (None,)
    migrate(command.upgrade, "0009_reports")
    assert db.execute("SELECT to_regclass('public.reports')").fetchone() == ("reports",)


def test_one_report_per_week_and_week_end_is_the_sunday(rdb):
    rdb.execute("INSERT INTO reports (week_start, week_end, data) VALUES (%s, %s, '{}')",
                (WEEK, WEEK + timedelta(days=6)))
    with pytest.raises(psycopg.errors.UniqueViolation):
        rdb.execute("INSERT INTO reports (week_start, week_end, data) VALUES (%s, %s, '{}')",
                    (WEEK, WEEK + timedelta(days=6)))
    with pytest.raises(psycopg.errors.CheckViolation):
        rdb.execute("INSERT INTO reports (week_start, week_end, data) VALUES (%s, %s, '{}')",
                    (PREVIOUS, PREVIOUS + timedelta(days=7)))


# ------------------------------------------------------------------- the whole report

def test_a_report_counts_with_code_and_groups_with_the_model(week, model):
    calls = model(GOOD(week))

    response = post(week_start=str(WEEK))

    assert response.status_code == 200, response.text
    r = response.json()
    assert (r["week_start"], r["week_end"], r["time_zone"]) == (
        "2026-11-23", "2026-11-29", "Africa/Casablanca")
    assert r["totals"] == {"conversations": 2, "messages": 4, "handoffs": 1, "errors": 1,
                           "inquiries": 4, "questions": 3, "customers_waiting": 3}
    assert [(g["theme"], g["questions"], g["inquiries"], g["customers_waiting"]) for g in r["groups"]] == [
        ("Loyalty and rewards", 2, 3, 2), ("Physical stores", 1, 1, 1)]
    assert [d["inquiries"] for d in r["inquiries_per_day"]] == [1, 0, 2, 0, 0, 0, 1]
    assert r["inquiries_per_day"][0]["date"] == "2026-11-23"
    # one call, topics and ids only: nothing from other weeks, no counts
    assert len(calls) == 1
    prompt = calls[0][0]
    assert f"{week['loyalty program']}: loyalty program" in prompt
    assert "old" not in prompt.split(":", 1)[1]
    assert calls[0][1] is reports.GROUPING_CONFIG


def test_numbers_written_by_the_model_are_ignored(week, model):
    output = GOOD(week)
    for g in output["groups"]:
        g.update(inquiries=999, questions=999, customers_waiting=999, count=999)
    output["totals"] = {"inquiries": 999}
    model(output)

    r = post(week_start=str(WEEK)).json()

    assert r["totals"]["inquiries"] == 4
    assert "999" not in json.dumps(r)


def test_the_report_is_saved_and_listed_and_readable(week, model):
    model(GOOD(week))
    made = post(week_start=str(WEEK)).json()

    listed = client.get("/admin/reports").json()["reports"]
    detail = client.get(f"/admin/reports/{made['id']}").json()

    assert [(r["id"], r["week_start"], r["week_end"], r["groups"], r["inquiries"]) for r in listed] == [
        (made["id"], "2026-11-23", "2026-11-29", 2, 4)]
    assert detail == made


def test_list_is_newest_week_first(week, model):
    model(GOOD(week))
    post(week_start=str(PREVIOUS))  # (holds only "old": grouped by the same script)
    model({"groups": [{"theme": "x", "question_ids": [week["old"]]}]})
    post(week_start=str(PREVIOUS), replace=True)
    model(GOOD(week))
    post(week_start=str(WEEK))

    assert [r["week_start"] for r in client.get("/admin/reports").json()["reports"]] == [
        "2026-11-23", "2026-11-16"]


@pytest.mark.parametrize("bad", ["999", "0", "abc", "-1", "9" * 30, "１"])
def test_an_unknown_report_is_404(rdb, bad):
    response = client.get(f"/admin/reports/{bad}")

    assert response.status_code == 404
    assert response.json() == {"detail": f"report {bad} not found"}


def test_the_list_on_an_empty_database(rdb):
    assert client.get("/admin/reports").json() == {"reports": []}


# ------------------------------------------------------------------- the week boundary

def local_midnight_utc(day):
    """When `day` starts in Casablanca, as a UTC instant: Postgres's time-zone data
    decides (Morocco is UTC+1, or UTC+0 during Ramadan, by its own rules)."""
    with reports._connect() as conn:
        return conn.execute("SELECT (%s::date)::timestamp AT TIME ZONE 'Africa/Casablanca'",
                            (day,)).fetchone()[0]


def test_the_week_ends_at_local_midnight_between_sunday_and_monday(rdb, model):
    boundary = local_midnight_utc(date(2026, 11, 30))  # the next week starts here
    assert boundary.astimezone(UTC).time() in (
        datetime(2000, 1, 1, 23).time(), datetime(2000, 1, 1, 0).time())  # +1 or +0
    q = ledger(rdb, "late question")
    times = {
        "sunday 23:30 UTC": datetime(2026, 11, 29, 23, 30, tzinfo=UTC),
        "monday 00:30 UTC": datetime(2026, 11, 30, 0, 30, tzinfo=UTC),
        "30 min before local midnight": boundary - timedelta(minutes=30),
        "30 min after local midnight": boundary + timedelta(minutes=30),
    }
    for when in times.values():
        message(rdb, inquiry(rdb, q, when), "user", when)
    model({"groups": [{"theme": "Late", "question_ids": [q]}]})

    r = post(week_start=str(WEEK)).json()
    with reports._connect() as conn:
        next_week_over = WEEK + timedelta(days=7) <= reports.last_full_week(conn)
    nxt = post(week_start=str(WEEK + timedelta(days=7))).json() if next_week_over else None

    inside = [name for name, when in times.items() if when < boundary]
    assert "30 min before local midnight" in inside
    assert "30 min after local midnight" not in inside
    assert "monday 00:30 UTC" not in inside  # 00:30 or 01:30 on Monday, local
    assert (r["totals"]["inquiries"], r["totals"]["messages"]) == (len(inside), len(inside))
    assert r["inquiries_per_day"][6] == {"date": "2026-11-29", "inquiries": len(inside)}
    if nxt is not None:
        assert nxt["totals"]["inquiries"] == len(times) - len(inside)
        assert nxt["inquiries_per_day"][0]["inquiries"] == len(times) - len(inside)


def test_in_a_utc_plus_one_week_sunday_2330_utc_is_already_the_next_week(rdb, model):
    # July 2026: Morocco is UTC+1 (outside Ramadan) in the time-zone data, so local
    # midnight is 23:00 UTC. (The first assertion checks that, so a change in the
    # server's time-zone data shows up here, not as a confusing count.)
    week = date(2026, 7, 13)
    assert local_midnight_utc(date(2026, 7, 20)) == datetime(2026, 7, 19, 23, 0, tzinfo=UTC)
    assert local_midnight_utc(week) == datetime(2026, 7, 12, 23, 0, tzinfo=UTC)
    q = ledger(rdb, "late question")
    for when in (
        datetime(2026, 7, 19, 22, 30, tzinfo=UTC),  # Sunday 23:30 local: this week
        datetime(2026, 7, 19, 23, 30, tzinfo=UTC),  # Monday 00:30 local: next week
        datetime(2026, 7, 20, 0, 30, tzinfo=UTC),   # Monday 01:30 local: next week
        datetime(2026, 7, 12, 23, 30, tzinfo=UTC),  # Monday 00:30 local: this week (its start)
    ):
        message(rdb, inquiry(rdb, q, when), "user", when)
    model({"groups": [{"theme": "Late", "question_ids": [q]}]})

    r = post(week_start=str(week)).json()

    assert (r["totals"]["inquiries"], r["totals"]["messages"]) == (2, 2)
    assert [d["inquiries"] for d in r["inquiries_per_day"]] == [1, 0, 0, 0, 0, 0, 1]


def test_the_week_starts_at_local_midnight_on_monday(rdb, model):
    start = local_midnight_utc(WEEK)
    q = ledger(rdb, "early question")
    inquiry(rdb, q, start - timedelta(seconds=1))  # Sunday 23:59:59 local: week before
    inquiry(rdb, q, start)                          # Monday 00:00:00 local: this week
    model({"groups": [{"theme": "Early", "question_ids": [q]}]})

    r = post(week_start=str(WEEK)).json()

    assert r["totals"]["inquiries"] == 1
    assert r["inquiries_per_day"][0] == {"date": "2026-11-23", "inquiries": 1}


def test_the_default_is_the_last_full_week(rdb, model):
    with reports._connect() as conn:
        today = conn.execute("SELECT (now() AT TIME ZONE 'Africa/Casablanca')::date").fetchone()[0]

    r = client.post("/admin/reports/weekly").json()

    start = date.fromisoformat(r["week_start"])
    assert start.weekday() == 0
    assert start + timedelta(days=7) <= today < start + timedelta(days=14)


@pytest.mark.parametrize("body, expected", [
    ({"week_start": "2026-11-24"}, "must be a Monday"),
    ({"week_start": "2999-01-07"}, "not over yet"),
])
def test_a_bad_week_is_refused(rdb, body, expected):
    response = post(**body)

    assert response.status_code == 422
    assert expected in response.json()["detail"]
    assert client.get("/admin/reports").json() == {"reports": []}


@pytest.mark.parametrize("body", [{"week_start": "23/11/2026"}, {"week_start": "x"},
                                  {"replace": "maybe"}])
def test_a_malformed_body_is_a_detail_error(rdb, body):
    response = post(**body)

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)


def test_the_current_week_is_not_over(rdb):
    with reports._connect() as conn:
        monday = reports.last_full_week(conn) + timedelta(days=7)

    assert post(week_start=str(monday)).status_code == 422


# -------------------------------------------------------------- 409, replace, 502, empty

def test_a_second_report_for_the_same_week_is_409_unless_replace(week, model):
    model(GOOD(week))
    first = post(week_start=str(WEEK)).json()
    calls = model({"groups": [{"theme": "Everything", "question_ids": list(week.values())}]})
    before = len(calls)

    again = post(week_start=str(WEEK))
    assert again.status_code == 409
    assert "already exists" in again.json()["detail"]
    assert len(calls) == before  # refused before calling the model
    replaced = post(week_start=str(WEEK), replace=True).json()

    assert [g["theme"] for g in replaced["groups"]] == ["Everything"]
    listed = client.get("/admin/reports").json()["reports"]
    assert len(listed) == 1 and listed[0]["groups"] == 1
    assert client.get(f"/admin/reports/{first['id']}").json()["groups"][0]["theme"] == "Everything"


@pytest.mark.parametrize("output", [
    RuntimeError("Gemini down"),
    "not json at all",
    "",
    {"themes": []},
    {"groups": "loyalty"},
    {"groups": []},
    {"groups": [{"theme": "Invented only", "question_ids": [123456]}]},
    [1, 2, 3],
])
def test_an_unusable_model_answer_is_502_and_saves_nothing(week, model, output):
    model(output)

    response = post(week_start=str(WEEK))

    assert response.status_code == 502
    assert response.json()["detail"].startswith("could not group the topics")
    assert client.get("/admin/reports").json() == {"reports": []}


def test_a_failed_replace_keeps_the_old_report(week, model):
    model(GOOD(week))
    post(week_start=str(WEEK))
    model("garbage")

    assert post(week_start=str(WEEK), replace=True).status_code == 502
    assert client.get("/admin/reports").json()["reports"][0]["groups"] == 2


def test_an_empty_week_is_a_report_without_the_model(rdb, model):
    calls = model(RuntimeError("must not be called"))

    r = post(week_start=str(WEEK)).json()

    assert calls == []
    assert r["groups"] == []
    assert r["totals"] == {"conversations": 0, "messages": 0, "handoffs": 0, "errors": 0,
                           "inquiries": 0, "questions": 0, "customers_waiting": 0}
    assert [d["inquiries"] for d in r["inquiries_per_day"]] == [0] * 7


# ------------------------------------------------------------------ grouping validation

IDS = [1, 2, 3, 4]


def grouping(*groups):
    return json.dumps({"groups": [{"theme": t, "question_ids": ids} for t, ids in groups]})


def test_a_clean_grouping_is_kept():
    assert validate_grouping(grouping(("A", [1, 2]), ("B", [3, 4])), IDS) == {"A": [1, 2], "B": [3, 4]}


def test_forgotten_ids_go_to_other():
    assert validate_grouping(grouping(("A", [1])), IDS) == {"A": [1], OTHER: [2, 3, 4]}


def test_forgotten_ids_join_the_models_own_other_group():
    assert validate_grouping(grouping(("A", [1]), ("other", [2])), IDS) == {"A": [1], "other": [2, 3, 4]}


def test_invented_ids_are_dropped():
    assert validate_grouping(grouping(("A", [1, 99, -5]), ("B", [2, 3, 4])), IDS) == {
        "A": [1], "B": [2, 3, 4]}


def test_a_duplicate_stays_in_the_first_group_only():
    assert validate_grouping(grouping(("A", [1, 2, 2]), ("B", [2, 3, 4])), IDS) == {
        "A": [1, 2], "B": [3, 4]}


def test_non_integer_ids_are_dropped():
    assert validate_grouping(grouping(("A", [1, "2", 3.0, True, None]), ("B", [2, 3, 4])), IDS) == {
        "A": [1], "B": [2, 3, 4]}


def test_a_group_left_empty_disappears():
    assert validate_grouping(grouping(("A", [99]), ("B", [1, 2, 3, 4])), IDS) == {"B": [1, 2, 3, 4]}


def test_themes_with_the_same_name_are_merged():
    assert validate_grouping(grouping(("Stores", [1]), (" stores ", [2]), ("X", [3, 4])), IDS) == {
        "Stores": [1, 2], "X": [3, 4]}


def test_theme_names_are_trimmed_and_cut():
    long = "  Loyalty   " + "a" * 200
    out = validate_grouping(grouping((long, [1, 2]), ("", [3]), (None, [4])), IDS)

    names = list(out)
    assert names[0] == ("Loyalty " + "a" * 200)[:THEME_MAX_CHARS]
    assert len(names[0]) <= THEME_MAX_CHARS
    assert out[OTHER] == [3, 4]  # an empty or missing name is "Other"


@pytest.mark.parametrize("text", ["{", "null", "[]", '{"groups": {}}', '{"groups": [1, "a"]}',
                                  grouping(("A", [99]))])
def test_unusable_groupings_raise(text):
    with pytest.raises(ValueError):
        validate_grouping(text, IDS)


# --------------------------------------------------------------------------------- CLI

def test_the_cli_builds_and_prints_the_report(week, model, capsys):
    model(GOOD(week))

    code = admin.main(["report", "--week-start", str(WEEK)])

    out = capsys.readouterr().out
    assert code == 0
    assert "week 2026-11-23 to 2026-11-29" in out
    assert "4 inquiries on 3 questions" in out
    assert "Loyalty and rewards" in out
    assert len(client.get("/admin/reports").json()["reports"]) == 1


def test_the_cli_refuses_a_second_report_then_replaces(week, model, capsys):
    model(GOOD(week))
    admin.main(["report", "--week-start", str(WEEK)])

    assert admin.main(["report", "--week-start", str(WEEK)]) == 2
    assert "already exists" in capsys.readouterr().err
    assert admin.main(["report", "--week-start", str(WEEK), "--replace"]) == 0


def test_the_cli_reports_a_model_failure(week, model, capsys):
    model("garbage")

    assert admin.main(["report", "--week-start", str(WEEK)]) == 1
    assert "could not group the topics" in capsys.readouterr().err
    assert client.get("/admin/reports").json() == {"reports": []}


# ------------------------------------------------------------------- weeks list, 409 week

def test_weeks_list_is_newest_first_from_the_last_full_week(rdb):
    with reports._connect() as conn:
        newest = reports.last_full_week(conn)

    body = client.get("/admin/reports/weeks?count=3").json()

    starts = [w["week_start"] for w in body["weeks"]]
    assert starts == [str(newest - timedelta(days=7 * i)) for i in range(3)]
    first = body["weeks"][0]
    assert first["week_end"] == str(newest + timedelta(days=6))
    assert first["has_report"] is False and first["report_id"] is None
    assert len(client.get("/admin/reports/weeks").json()["weeks"]) == 12


def test_weeks_list_marks_the_weeks_with_a_report(rdb):
    with reports._connect() as conn:
        newest = reports.last_full_week(conn)
    older = newest - timedelta(days=14)
    ids = [rdb.execute("INSERT INTO reports (week_start, week_end, data) VALUES (%s, %s, '{}') "
                       "RETURNING id", (older, older + timedelta(days=6))).fetchone()[0]]

    weeks = client.get("/admin/reports/weeks?count=3").json()["weeks"]

    assert [(w["has_report"], w["report_id"]) for w in weeks] == [
        (False, None), (False, None), (True, ids[0])]


@pytest.mark.parametrize("count", [0, 105, -1, "x"])
def test_weeks_count_out_of_range_is_422(rdb, count):
    assert client.get(f"/admin/reports/weeks?count={count}").status_code == 422


def test_weeks_count_104_is_allowed(rdb):
    assert len(client.get("/admin/reports/weeks?count=104").json()["weeks"]) == 104


def test_the_409_names_the_week(week, model):
    model(GOOD(week))
    post(week_start=str(WEEK))

    again = post(week_start=str(WEEK))

    assert again.status_code == 409
    assert again.json()["week_start"] == str(WEEK)
    assert "already exists" in again.json()["detail"]
