import { useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import STRINGS from "../strings";
import { generateReport, listReportWeeks } from "../api";
import useRequest from "../useRequest";
import { formatWeek } from "../format";
import { addDays, casablancaToday, finishedWeeks } from "../weeks";
import ConfirmDialog from "./ConfirmDialog";
import Notice from "./Notice";

const T = STRINGS.reports;
const WEEKS_OFFERED = 12;
// The API says nothing was saved for these (app.reports.ReportError).
const NOTHING_SAVED = [409, 422, 502];

function range(monday) {
  return formatWeek(monday, addDays(monday, 6));
}

function weekRange(w) {
  return formatWeek(w.week_start, w.week_end);
}

// POST /admin/reports/weekly behind a confirmation; a 409 offers "Replace it", which
// is the API's replace option behind a second confirmation. `existing`: the week_start
// of every saved report (to mark them in the week list). `onDone` reloads the list.
export default function GenerateReport({ existing, onDone }) {
  // The server's list of weeks. An older server has no such route (null), and a failed
  // load also falls back to the weeks worked out here, so generating still works.
  const weeksRequest = useRequest(() => listReportWeeks(WEEKS_OFFERED), []);
  const fallback = useMemo(
    () =>
      finishedWeeks(casablancaToday(), WEEKS_OFFERED).map((monday) => ({
        week_start: monday,
        week_end: addDays(monday, 6),
        has_report: existing.includes(monday),
      })),
    [existing],
  );
  const weeks = weeksRequest.data?.length ? weeksRequest.data : fallback;
  const [week, setWeek] = useState(""); // "": the API picks the last finished week
  const [confirm, setConfirm] = useState(null); // null | "generate" | "replace"
  const [running, setRunning] = useState(false);
  const [conflict, setConflict] = useState(null); // the 409: {text, weekStart}
  const [notice, setNotice] = useState(null);
  const busy = useRef(false);

  const chosen = weeks.find((w) => w.week_start === week) ?? weeks[0];
  const label = week ? weekRange(chosen) : T.lastWeekOption(weekRange(weeks[0]));
  // The week a 409 is about: the one the server names, else the one chosen.
  const conflictRange = conflict?.weekStart ? range(conflict.weekStart) : weekRange(chosen);

  function mark(w, text) {
    return w.has_report ? `${text} · ${T.hasReport}` : text;
  }

  async function run(replace) {
    if (busy.current) return;
    busy.current = true;
    setRunning(true);
    setNotice(null);
    try {
      const report = await generateReport({ weekStart: week || null, replace });
      setConflict(null);
      setNotice({ kind: "success", report });
      onDone();
      weeksRequest.reload();
    } catch (e) {
      if (e.status === 409 && !replace) {
        setConflict({ text: e.message, weekStart: e.weekStart });
      } else {
        setConflict(null);
        setNotice({ kind: "error", text: T.failed(e.message), nothingSaved: NOTHING_SAVED.includes(e.status) });
      }
    } finally {
      busy.current = false;
      setRunning(false);
      setConfirm(null);
    }
  }

  return (
    <section className="card" aria-labelledby="generate-title">
      <h2 className="card__title" id="generate-title">{T.generateTitle}</h2>
      <p className="muted small">{T.generateHint}</p>
      <div className="actions-row">
        <label className="toolbar-label">
          {T.weekLabel}{" "}
          <select
            value={week}
            disabled={running}
            onChange={(e) => {
              setWeek(e.target.value);
              setConflict(null);
              setNotice(null);
            }}
          >
            <option value="">{mark(weeks[0], T.lastWeekOption(weekRange(weeks[0])))}</option>
            {weeks.slice(1).map((w) => (
              <option key={w.week_start} value={w.week_start}>{mark(w, T.weekOption(weekRange(w)))}</option>
            ))}
          </select>
        </label>
        <button type="button" className="btn btn--primary" disabled={running || weeksRequest.loading} onClick={() => setConfirm("generate")}>
          {running ? T.workingShort : T.generate}
        </button>
      </div>
      {running && <p className="muted" role="status">{T.working}</p>}

      {conflict && !running && (
        <Notice kind="error">
          {T.exists(conflict.text)}{" "}
          <button type="button" className="btn btn--small" onClick={() => setConfirm("replace")}>
            {T.replace}
          </button>
        </Notice>
      )}
      {notice?.kind === "success" && (
        <Notice kind="success" onDismiss={() => setNotice(null)}>
          {T.generated(formatWeek(notice.report.week_start, notice.report.week_end))}{" "}
          <Link className="link" to={`/reports/${notice.report.id}`}>{T.openReport}</Link>
        </Notice>
      )}
      {notice?.kind === "error" && (
        <Notice kind="error" onDismiss={() => setNotice(null)}>
          {notice.text}
          {notice.nothingSaved && <> {T.nothingSaved}</>}
        </Notice>
      )}

      {confirm === "generate" && (
        <ConfirmDialog
          title={T.confirmTitle}
          confirmLabel={running ? T.workingShort : T.confirmGenerate}
          cancelLabel={STRINGS.common.cancel}
          confirmTone="primary"
          busy={running}
          onConfirm={() => run(false)}
          onCancel={() => setConfirm(null)}
        >
          <p>{T.confirmWeek(label)}</p>
          <p>{T.confirmText}</p>
        </ConfirmDialog>
      )}
      {confirm === "replace" && (
        <ConfirmDialog
          title={T.replaceNamed(conflictRange)}
          confirmLabel={running ? T.workingShort : T.confirmReplace}
          cancelLabel={STRINGS.common.cancel}
          busy={running}
          onConfirm={() => run(true)}
          onCancel={() => setConfirm(null)}
        >
          <p>{T.confirmWeek(conflictRange)}</p>
          <p>{T.replaceText}</p>
        </ConfirmDialog>
      )}
    </section>
  );
}
