"""Admin command line.

    python -m app.cli.admin list                  waiting inquiries
    python -m app.cli.admin answer ID "text"      answer ledger question ID for everyone waiting
    python -m app.cli.admin report [--week-start YYYY-MM-DD] [--replace]
                                              build and save the weekly report (the
                                              dashboard also makes it on its own; a
                                              cron job can run this every Monday)

Exit code: 0 ok, 1 some replies were not delivered, 2 bad request (nothing written).
"""
import argparse
import sys
from datetime import date

from app.agent.admin_reply import answer_inquiry
from app.services.admin_answers import AdminAnswerError, list_waiting


def _list():
    rows = list_waiting()
    if not rows:
        print("No waiting inquiries.")
        return 0
    print(f"{'inquiry':>7}  {'ledger':>6}  {'freq':>4}  {'conv':>6}  {'raised':<16}  topic")
    for r in rows:
        print(
            f"{r.inquiry_id:>7}  {r.ledger_id:>6}  {r.frequency:>4}  {r.conversation_id:>6}  "
            f"{r.created_at:%Y-%m-%d %H:%M}  {r.topic}"
        )
    return 0


def _answer(ledger_id, text):
    try:
        results = answer_inquiry(ledger_id, text)
    except AdminAnswerError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    for r in results:
        print(f"[{r.status}] inquiry {r.inquiry_id}, conversation {r.conversation_id}")
        print(f"    {r.reply if r.reply is not None else r.error}")
    delivered = sum(r.status == "delivered" for r in results)
    print(f"{delivered}/{len(results)} delivered")
    return 0 if delivered == len(results) else 1


def _percent(value):
    return "no ratings" if value is None else f"{value:.0%}"


def _report(week_start, replace):
    from app.services.reports import ReportError, build_weekly_report

    try:
        report = build_weekly_report(week_start, replace)
    except ReportError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    now, before = report["totals"], report["previous_totals"]
    print(f"Report {report['id']}: week {report['week_start']} to {report['week_end']} "
          f"({report['time_zone']})")
    print(f"{now['conversations']} conversations (previous week {before['conversations']}), "
          f"{now['handoffs']} handoffs ({before['handoffs']}), "
          f"satisfaction {_percent(now['satisfaction'])} ({_percent(before['satisfaction'])})")
    for gap in report["top_gaps"]:
        print(f"  gap: {gap['count']:>3}x  {gap['topic']}  ({gap['suggestion']})")
    for item in report["improved"]:
        print(f"  improved: {item['topic']}")
    return 0


def main(argv=None):
    # Arabic and French replies must print on a Windows console too
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="python -m app.cli.admin")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="list the waiting inquiries")
    answer = commands.add_parser("answer", help="answer one ledger question")
    answer.add_argument("ledger_id", type=int)
    answer.add_argument("text", help="the admin's answer")
    report = commands.add_parser("report", help="build and save the weekly report")
    report.add_argument("--week-start", type=date.fromisoformat, default=None,
                        help="the Monday of the week (default: the last full week)")
    report.add_argument("--replace", action="store_true",
                        help="replace the saved report of that week")
    args = parser.parse_args(argv)
    if args.command == "list":
        return _list()
    if args.command == "report":
        return _report(args.week_start, args.replace)
    return _answer(args.ledger_id, args.text)


if __name__ == "__main__":
    sys.exit(main())
