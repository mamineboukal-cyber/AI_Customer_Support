import { Link } from "react-router";
import STRINGS from "../strings";
import { getReport, listReports } from "../api";
import { formatWeek } from "../format";
import useRequest from "../useRequest";
import RequestStatus from "./RequestStatus";
import EmptyState from "./EmptyState";
import { formatRate } from "./WeekComparison";

const T = STRINGS.home;

// The list gives only a few figures, so the newest report is then read for its gaps.
async function loadLatest() {
  const reports = await listReports(); // newest week first
  return { report: reports.length ? await getReport(reports[0].id) : null };
}

export default function LatestReport() {
  const request = useRequest(loadLatest, []);
  const report = request.data?.report;

  return (
    <section className="card" aria-labelledby="latest-title" aria-busy={request.loading}>
      <h2 className="card__title" id="latest-title">{T.reportTitle}</h2>
      <RequestStatus request={request} loadingText={T.reportLoading} errorText={T.reportError} />
      {request.data && !report && (
        <EmptyState icon="reports">
          <p className="muted">{T.reportEmpty}</p>
          <p className="card__foot"><Link className="foot-link" to="/reports">{T.reportAll}</Link></p>
        </EmptyState>
      )}
      {report && (
        <>
          <h3 className="theme__name latest__week">{T.reportWeek(formatWeek(report.week_start, report.week_end))}</h3>
          <p className="muted small">
            {T.reportSummary(report.totals.conversations ?? 0, formatRate(report.totals.satisfaction))}
          </p>
          {report.top_gaps.length === 0 ? (
            <p className="muted">{T.reportNoGaps}</p>
          ) : (
            <ul className="row-list" aria-label={T.reportTopGaps}>
              {/* the API's order: most frequent first */}
              {report.top_gaps.map((g) => (
                <li key={g.topic} className="row-list__item row-list__item--static">
                  <span className="dot dot--accent" aria-hidden="true" />
                  <span className="row-list__text">{g.topic}</span>
                  <span className="muted small">{T.gapTimes(g.count)}</span>
                </li>
              ))}
            </ul>
          )}
          <p className="card__foot"><Link className="foot-link" to={`/reports/${report.id}`}>{T.reportOpen}</Link></p>
        </>
      )}
    </section>
  );
}
