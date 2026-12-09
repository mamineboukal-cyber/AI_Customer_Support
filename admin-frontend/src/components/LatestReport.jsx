import { Link } from "react-router";
import STRINGS from "../strings";
import { getReport, listReports } from "../api";
import { formatDate, formatWeek } from "../format";
import useRequest from "../useRequest";
import RequestStatus from "./RequestStatus";
import EmptyState from "./EmptyState";

const T = STRINGS.home;
const TOP = 3;

// The list gives only counts, so the newest report is then read for its themes.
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
          <p className="card__foot"><Link className="foot-link" to="/reports">{T.reportGenerate}</Link></p>
        </EmptyState>
      )}
      {report && (
        <>
          <h3 className="theme__name latest__week">{T.reportWeek(formatWeek(report.week_start, report.week_end))}</h3>
          <p className="muted small">
            {T.reportSummary(report.totals.inquiries ?? 0, report.groups.length)} {formatDate(report.created_at)}
          </p>
          {report.groups.length === 0 ? (
            <p className="muted">{T.reportNoThemes}</p>
          ) : (
            <ul className="row-list" aria-label={T.reportTopThemes}>
              {/* the API's order: most asked first, "Other" last */}
              {report.groups.slice(0, TOP).map((g) => (
                <li key={g.theme} className="row-list__item row-list__item--static">
                  <span className="dot dot--accent" aria-hidden="true" />
                  <span className="row-list__text">{g.theme}</span>
                  <span className="muted small">{T.themeInquiries(g.inquiries)}</span>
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
