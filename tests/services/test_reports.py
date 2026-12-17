"""Weekly report (app/services/reports.py, /admin/reports, python -m app.cli.admin report) on the
throwaway test DB (conftest.py). Gaps are grouped with a fake embedder: no model."""
from datetime import UTC, date, datetime, timedelta

import numpy as np
import psycopg
import pytest
from alembic import command
from fastapi.testclient import TestClient

from app.cli import admin
from app.main import app
from app.services import knowledge_gaps, reports

client = TestClient(app)
WEEK = date(2026, 11, 23)  # a Monday
PREVIOUS = date(2026, 11, 16)
# Around midday UTC every day is the same day in Casablanca (UTC+0 or UTC+1)
START_UTC = datetime(2026, 11, 23, 0, 0, tzinfo=UTC)

# Each first word picks one axis: texts sharing their first word mean "the same".
AXES = {"loyalty": 0, "points": 0, "delivery": 1, "warranty": 2, "store": 3, "late": 4}


def fake_embed(texts):
    vectors = np.zeros((len(texts), 8))
    for row, text in enumerate(texts):
        words = text.lower().split()
        vectors[row, AXES.get(words[0] if words else "", 7)] = 1.0
    return vectors


@pytest.fixture
def rdb(memory_db, monkeypatch):
    monkeypatch.setattr(knowledge_gaps, "_default_embed", fake_embed)
    memory_db.execute("TRUNCATE reports RESTART IDENTITY")
    yield memory_db
    memory_db.execute("TRUNCATE reports RESTART IDENTITY")


def conversation(db):
    return db.execute("INSERT INTO conversations DEFAULT VALUES RETURNING id").fetchone()[0]


def message(db, cid, role, when, kind=None, content="x", rating=None, rated_at=None):
    if role == "assistant" and kind is None:
        kind = "normal"
    return db.execute(
        "INSERT INTO messages (conversation_id, role, content, reply_kind, created_at, rating, "
        "rated_at) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (cid, role, content, kind, when, rating, rated_at)).fetchone()[0]


def ledger(db, topic):
    return db.execute(
        "INSERT INTO unanswered_questions (question, normalized_question) VALUES (%s, %s) "
        "RETURNING id", (topic, topic.lower())).fetchone()[0]


def bare_inquiry(db, qid, when):
    """Only the inquiry row (no messages), in a new conversation."""
    cid = conversation(db)
    db.execute("INSERT INTO admin_inquiries (unanswered_question_id, conversation_id, created_at) "
               "VALUES (%s, %s, %s)", (qid, cid, when))
    return cid


def inquiry(db, qid, when, text):
    """A customer asks `text`, the bot promises to come back: an inquiry."""
    cid = conversation(db)
    mid = message(db, cid, "user", when, content=text)
    message(db, cid, "assistant", when, "inquiry")
    db.execute("INSERT INTO admin_inquiries (unanswered_question_id, conversation_id, message_id, "
               "created_at) VALUES (%s, %s, %s, %s)", (qid, cid, mid, when))


def handoff(db, text, when):
    cid = conversation(db)
    message(db, cid, "user", when, content=text)
    message(db, cid, "assistant", when, "handoff")


def rated(db, text, when, rating):
    cid = conversation(db)
    message(db, cid, "user", when, content=text)
    message(db, cid, "assistant", when, rating=rating, rated_at=when)


def save_answer(db, qid):
    db.execute("INSERT INTO document_chunks (unanswered_question_id, content) VALUES (%s, 'a')",
               (qid,))


def at(day, hour=12):
    """A UTC time on day `day` (0 = Monday) of WEEK, well inside the local day."""
    return START_UTC + timedelta(days=day, hours=hour)


def post(**body):
    return client.post("/admin/reports/weekly", json=body)


@pytest.fixture
def weeks(rdb):
    """The previous week: a delivery question handed over (a handoff, not a gap), a
    warranty gap (thumbs down), a store question the team then answered and saved, 2
    replies rated up.
    WEEK: loyalty asked twice (inquiries) and a loyalty complaint handed over (not a
    gap), the warranty gap again, 2 replies rated up. Nothing from the week after
    counts."""
    db = rdb
    store, loyalty = ledger(db, "store in dubai"), ledger(db, "loyalty program")
    handoff(db, "delivery to Laayoune?", at(-6))
    rated(db, "warranty on a cracked screen?", at(-5), -1)
    inquiry(db, store, at(-4), "store in Dubai?")
    save_answer(db, store)
    rated(db, "hello", at(-3), 1)
    rated(db, "thanks", at(-2), 1)

    inquiry(db, loyalty, at(0), "loyalty card?")
    inquiry(db, loyalty, at(2), "points for my orders?")
    rated(db, "warranty for a laptop bought abroad", at(3), -1)
    rated(db, "price of K2", at(4), 1)
    rated(db, "price of M1", at(4), 1)
    handoff(db, "loyalty points lost", at(6))

    handoff(db, "delivery again", at(8))  # the week after
    return {"store": store, "loyalty": loyalty}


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


# --------------------------------------------------------- the comparison with last week

def test_the_week_is_compared_with_the_previous_week(weeks):
    response = post(week_start=str(WEEK))

    assert response.status_code == 200, response.text
    r = response.json()
    assert (r["version"], r["week_start"], r["week_end"], r["previous_week_start"],
            r["time_zone"]) == (3, "2026-11-23", "2026-11-29", "2026-11-16", "Africa/Casablanca")
    assert r["totals"] == {"conversations": 6, "messages": 12, "handoffs": 1, "errors": 0,
                           "inquiries": 2, "ratings_up": 2, "ratings_down": 1,
                           "satisfaction": 0.6667}
    assert r["previous_totals"] == {"conversations": 5, "messages": 10, "handoffs": 1,
                                    "errors": 0, "inquiries": 1, "ratings_up": 2,
                                    "ratings_down": 1, "satisfaction": 0.6667}
    assert {c["metric"]: (c["this_week"], c["previous_week"], c["change"], c["trend"],
                          c["better"]) for c in r["comparison"]} == {
        "conversations": (6, 5, 1, "up", None),
        "handoffs": (1, 1, 0, "same", None),
        "satisfaction": (0.6667, 0.6667, 0, "same", None),
    }
    assert [d["inquiries"] for d in r["inquiries_per_day"]] == [1, 0, 1, 0, 0, 0, 0]
    assert r["inquiries_per_day"][0]["date"] == "2026-11-23"


@pytest.mark.parametrize("metric, now, before, trend, better", [
    ("handoffs", 2, 5, "down", True),
    ("handoffs", 5, 2, "up", False),
    ("satisfaction", 0.9, 0.7, "up", True),
    ("satisfaction", 0.5, 0.7, "down", False),
    ("conversations", 9, 3, "up", None),
    ("satisfaction", None, 0.7, None, None),
])
def test_a_trend_says_whether_it_is_good_news(metric, now, before, trend, better):
    this_week = {"conversations": 1, "handoffs": 1, "satisfaction": 0.5, metric: now}
    previous = {"conversations": 1, "handoffs": 1, "satisfaction": 0.5, metric: before}

    row = next(c for c in reports.compare(this_week, previous) if c["metric"] == metric)

    assert (row["trend"], row["better"]) == (trend, better)


def test_satisfaction_counts_ratings_given_that_week_and_is_none_without_any(rdb):
    cid = conversation(rdb)
    # a reply of the week before, rated during WEEK: counts in WEEK
    message(rdb, cid, "assistant", at(-3), rating=-1, rated_at=at(1))
    for _ in range(3):
        message(rdb, cid, "assistant", at(1), rating=1, rated_at=at(1))

    r = post(week_start=str(WEEK)).json()

    assert r["totals"]["satisfaction"] == 0.75
    assert r["previous_totals"]["satisfaction"] is None
    sat = next(c for c in r["comparison"] if c["metric"] == "satisfaction")
    assert (sat["change"], sat["trend"], sat["better"]) == (None, None, None)


# -------------------------------------------------------------- top gaps, what improved

def test_the_top_gaps_are_the_weeks_knowledge_gaps_with_what_to_do(weeks):
    r = post(week_start=str(WEEK)).json()

    assert [(g["topic"], g["count"], g["suggestion"]) for g in r["top_gaps"]] == [
        ("loyalty program", 2, "answer_inquiry"),
        ("warranty for a laptop bought abroad", 1, "fix_document"),
    ]
    loyalty = r["top_gaps"][0]
    assert loyalty["reasons"] == {"inquiry": 2, "handoff": 0, "thumbs_down": 0}
    assert loyalty["ledger_ids"] == [weeks["loyalty"]]
    assert loyalty["questions"] == ["points for my orders?", "loyalty card?"]
    assert (r["gaps_total"], r["grouping"]) == (3, "meaning")


def test_a_handoff_alone_is_not_a_top_gap_but_still_a_handoff(rdb):
    for k in range(3):
        handoff(rdb, "My order arrived damaged, I want to speak to a real person", at(k))

    r = post(week_start=str(WEEK)).json()

    assert (r["top_gaps"], r["gaps_total"]) == ([], 0)
    assert r["totals"]["handoffs"] == 3


def test_only_the_three_most_frequent_gaps_are_kept(rdb):
    for text, times in (("store hours", 1), ("delivery fee", 4), ("warranty claim", 3),
                        ("loyalty card", 2), ("late order", 5)):
        for k in range(times):
            rated(rdb, text, at(k), -1)

    r = post(week_start=str(WEEK)).json()

    assert [(g["topic"], g["count"], g["suggestion"]) for g in r["top_gaps"]] == [
        ("late order", 5, "fix_document"), ("delivery fee", 4, "fix_document"),
        ("warranty claim", 3, "fix_document")]
    assert r["gaps_total"] == 15


def test_what_improved_are_last_weeks_gaps_no_one_ran_into_again(weeks):
    r = post(week_start=str(WEEK)).json()

    # the warranty gap came back this week, so it did not improve; the delivery
    # handoff was never a gap
    assert r["improved"] == [
        {"topic": "store in dubai", "previous_count": 1, "saved_answer": True},
    ]


def test_a_gap_answered_and_saved_since_is_not_a_top_gap(rdb):
    q = ledger(rdb, "loyalty program")
    inquiry(rdb, q, at(1), "loyalty card?")
    save_answer(rdb, q)

    r = post(week_start=str(WEEK)).json()

    assert (r["top_gaps"], r["gaps_total"]) == ([], 0)


def test_the_gaps_are_grouped_by_text_when_the_embedding_model_fails(weeks, monkeypatch):
    def broken(texts):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(knowledge_gaps, "_default_embed", broken)

    r = post(week_start=str(WEEK)).json()

    assert r["grouping"] == "exact"
    assert r["top_gaps"][0]["topic"] == "loyalty program"


@pytest.mark.parametrize("reasons, expected", [
    (["inquiry", "thumbs_down"], "answer_inquiry"),
    (["handoff", "thumbs_down"], "fix_document"),
    (["thumbs_down"], "fix_document"),
])
def test_the_suggestion_follows_the_reasons(reasons, expected):
    assert reports.suggestion([{"reasons": reasons}]) == expected


def test_an_empty_week_is_an_empty_report(rdb):
    r = post(week_start=str(WEEK)).json()

    assert (r["top_gaps"], r["improved"], r["gaps_total"]) == ([], [], 0)
    assert r["totals"] == {"conversations": 0, "messages": 0, "handoffs": 0, "errors": 0,
                           "inquiries": 0, "ratings_up": 0, "ratings_down": 0,
                           "satisfaction": None}
    assert [d["inquiries"] for d in r["inquiries_per_day"]] == [0] * 7


# ------------------------------------------------------- saved, listed, made on its own

def listed(week_start):
    return [r for r in client.get("/admin/reports").json()["reports"]
            if r["week_start"] == str(week_start)]


def test_the_report_is_saved_and_listed_and_readable(weeks):
    made = post(week_start=str(WEEK)).json()

    rows = listed(WEEK)
    detail = client.get(f"/admin/reports/{made['id']}").json()

    assert [(r["id"], r["week_end"], r["conversations"], r["handoffs"], r["satisfaction"],
             r["top_gap"]) for r in rows] == [
        (made["id"], "2026-11-29", 6, 1, 0.6667, "loyalty program")]
    assert detail == made


def test_the_list_makes_the_last_finished_weeks_report_once(rdb):
    with reports.connect() as conn:
        last = reports.last_full_week(conn)

    first = client.get("/admin/reports").json()["reports"]
    again = client.get("/admin/reports").json()["reports"]

    assert [r["week_start"] for r in first] == [str(last)]
    assert again == first
    assert rdb.execute("SELECT count(*) FROM reports").fetchone()[0] == 1


def test_the_list_is_newest_week_first(weeks):
    post(week_start=str(PREVIOUS))
    post(week_start=str(WEEK))

    starts = [r["week_start"] for r in client.get("/admin/reports").json()["reports"]]

    assert starts[-2:] == ["2026-11-23", "2026-11-16"]
    assert starts == sorted(starts, reverse=True)


def test_a_report_in_the_old_format_is_rebuilt_when_opened(weeks, rdb):
    old_id = rdb.execute(
        "INSERT INTO reports (week_start, week_end, data) VALUES (%s, %s, %s) RETURNING id",
        (WEEK, WEEK + timedelta(days=6), '{"groups": [], "totals": {"inquiries": 4}}'),
    ).fetchone()[0]

    (before,) = listed(WEEK)
    opened = client.get(f"/admin/reports/{old_id}").json()
    (after,) = listed(WEEK)

    assert (before["conversations"], before["top_gap"]) == (None, None)
    assert (opened["id"], opened["version"], opened["top_gaps"][0]["topic"]) == (
        old_id, 3, "loyalty program")
    assert (after["id"], after["conversations"]) == (old_id, 6)


def test_a_week_with_an_old_format_report_is_rebuilt_without_replace(weeks, rdb):
    rdb.execute("INSERT INTO reports (week_start, week_end, data) VALUES (%s, %s, '{}')",
                (WEEK, WEEK + timedelta(days=6)))

    response = post(week_start=str(WEEK))

    assert response.status_code == 200
    assert response.json()["totals"]["conversations"] == 6


def test_a_second_report_for_the_same_week_is_409_unless_replace(weeks, rdb):
    first = post(week_start=str(WEEK)).json()
    handoff(rdb, "delivery late", at(5))

    again = post(week_start=str(WEEK))
    replaced = post(week_start=str(WEEK), replace=True).json()

    assert again.status_code == 409
    assert again.json()["week_start"] == str(WEEK)
    assert "already exists" in again.json()["detail"]
    assert (replaced["id"], replaced["totals"]["handoffs"]) == (first["id"], 2)
    assert client.get(f"/admin/reports/{first['id']}").json()["totals"]["handoffs"] == 2


@pytest.mark.parametrize("bad", ["999", "0", "abc", "-1", "9" * 30, "１"])
def test_an_unknown_report_is_404(rdb, bad):
    response = client.get(f"/admin/reports/{bad}")

    assert response.status_code == 404
    assert response.json() == {"detail": f"report {bad} not found"}


# ------------------------------------------------------------------- the week boundary

def local_midnight_utc(day):
    """When `day` starts in Casablanca, as a UTC instant: Postgres's time-zone data
    decides (Morocco is UTC+1, or UTC+0 during Ramadan, by its own rules)."""
    with reports.connect() as conn:
        return conn.execute("SELECT (%s::date)::timestamp AT TIME ZONE 'Africa/Casablanca'",
                            (day,)).fetchone()[0]


def test_the_week_ends_at_local_midnight_between_sunday_and_monday(rdb):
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
        message(rdb, bare_inquiry(rdb, q, when), "user", when)

    r = post(week_start=str(WEEK)).json()
    with reports.connect() as conn:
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


def test_in_a_utc_plus_one_week_sunday_2330_utc_is_already_the_next_week(rdb):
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
        message(rdb, bare_inquiry(rdb, q, when), "user", when)

    r = post(week_start=str(week)).json()

    assert (r["totals"]["inquiries"], r["totals"]["messages"]) == (2, 2)
    assert [d["inquiries"] for d in r["inquiries_per_day"]] == [1, 0, 0, 0, 0, 0, 1]


def test_the_week_starts_at_local_midnight_on_monday(rdb):
    start = local_midnight_utc(WEEK)
    q = ledger(rdb, "early question")
    bare_inquiry(rdb, q, start - timedelta(seconds=1))  # Sunday 23:59:59 local: week before
    bare_inquiry(rdb, q, start)                          # Monday 00:00:00 local: this week

    r = post(week_start=str(WEEK)).json()

    assert r["totals"]["inquiries"] == 1
    assert r["inquiries_per_day"][0] == {"date": "2026-11-23", "inquiries": 1}


def test_the_default_is_the_last_full_week(rdb):
    with reports.connect() as conn:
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
    assert rdb.execute("SELECT count(*) FROM reports").fetchone()[0] == 0


@pytest.mark.parametrize("body", [{"week_start": "23/11/2026"}, {"week_start": "x"},
                                  {"replace": "maybe"}])
def test_a_malformed_body_is_a_detail_error(rdb, body):
    response = post(**body)

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)


def test_the_current_week_is_not_over(rdb):
    with reports.connect() as conn:
        monday = reports.last_full_week(conn) + timedelta(days=7)

    assert post(week_start=str(monday)).status_code == 422


# --------------------------------------------------------------------------------- CLI

def test_the_cli_builds_and_prints_the_report(weeks, capsys):
    code = admin.main(["report", "--week-start", str(WEEK)])

    out = capsys.readouterr().out
    assert code == 0
    assert "week 2026-11-23 to 2026-11-29" in out
    assert "6 conversations (previous week 5), 1 handoffs (1), satisfaction 67% (67%)" in out
    assert "gap:   2x  loyalty program  (answer_inquiry)" in out
    assert "improved: store in dubai" in out
    assert len(listed(WEEK)) == 1


def test_the_cli_refuses_a_second_report_then_replaces(weeks, capsys):
    admin.main(["report", "--week-start", str(WEEK)])

    assert admin.main(["report", "--week-start", str(WEEK)]) == 2
    assert "already exists" in capsys.readouterr().err
    assert admin.main(["report", "--week-start", str(WEEK), "--replace"]) == 0
