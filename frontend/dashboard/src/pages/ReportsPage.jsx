import { Link, useNavigate } from "react-router";
import STRINGS from "../strings";
import { listReports } from "../api";
import Timestamp from "../components/Timestamp";
import { formatNumber, formatWeek } from "../format";
import useRequest from "../useRequest";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import EmptyState from "../components/EmptyState";
import { formatRate } from "../components/WeekComparison";

const T = STRINGS.reports;

function Metric({ label, value, previous, rate = false, legacy }) {
  const display = rate && !legacy ? formatRate(value) : formatNumber(value);
  const compare = Number.isFinite(value) && Number.isFinite(previous);
  const delta = rate ? Math.round(value * 100) - Math.round(previous * 100) : value - previous;
  const amount = rate ? T.points(Math.abs(delta)) : formatNumber(Math.abs(delta));
  const direction = delta > 0 ? "up" : delta < 0 ? "down" : "same";
  const description = direction === "same" ? T.change.same : T.change[direction](amount);
  return (
    <td className="weekly-metric" data-label={label}>
      <span>{display}</span>
      {compare && (
        <span className={`weekly-trend weekly-trend--${direction}`} title={description}>
          <span aria-hidden="true">{delta === 0 ? "=" : delta > 0 ? "↑" : "↓"}</span>
          <span className="visually-hidden">{description}</span>
        </span>
      )}
    </td>
  );
}

export default function ReportsPage() {
  const navigate = useNavigate();
  // The server makes the last finished week's report when this list is first asked.
  const request = useRequest(listReports, []);
  const reports = request.data;

  return (
    <>
      <PageTitle>{STRINGS.nav.reports}</PageTitle>

      <section className="card weekly-reports" aria-labelledby="reports-title" aria-busy={request.loading}>
        <div className="card__head">
          <h2 className="card__title" id="reports-title">{T.listTitle}</h2>
          {reports && <span className="muted">{T.count(reports.length)}</span>}
        </div>
        <RequestStatus request={request} loadingText={T.loading} errorText={T.loadError} />
        {reports && reports.length === 0 && (
          <EmptyState icon="reports" title={T.emptyTitle}>
            <p className="muted">{T.emptyText}</p>
          </EmptyState>
        )}
        {reports && reports.length > 0 && (
          <table className="weekly-table" aria-label={T.listTitle}>
            <thead>
              <tr>
                <th scope="col">{T.colWeek}</th>
                <th scope="col" className="num">{T.colConversations}</th>
                <th scope="col" className="num">{T.colHandoffs}</th>
                <th scope="col" className="num">{T.colSatisfaction}</th>
                <th scope="col">{T.colTopGap}</th>
              </tr>
            </thead>
            <tbody>
              {reports.map((r, index) => {
                // The API returns newest first, but some weeks may be missing.
                const older = reports[index + 1];
                const previous = Date.parse(r.week_start) - Date.parse(older?.week_start) === 7 * 86400000
                  ? older : null;
                const legacy = r.conversations == null;
                const path = `/reports/${r.id}`;
                const range = formatWeek(r.week_start, r.week_end);
                return (
                  <tr key={r.id} onClick={(event) => {
                    if (!event.target.closest("a")) navigate(path);
                  }}>
                    <td className="weekly-week">
                      <Link to={path} title={range} aria-label={T.weekLink(range)}>
                        {formatWeek(r.week_start, r.week_end, true)}
                      </Link>
                      <div className="muted small">{legacy ? T.oldFormat : <Timestamp iso={r.created_at} />}</div>
                    </td>
                    <Metric label={T.colConversations} value={r.conversations} previous={previous?.conversations} />
                    <Metric label={T.colHandoffs} value={r.handoffs} previous={previous?.handoffs} />
                    <Metric label={T.colSatisfaction} value={r.satisfaction} previous={previous?.satisfaction} rate legacy={legacy} />
                    <td className="weekly-gap" data-label={T.colTopGap}>{r.top_gap ?? "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>
    </>
  );
}
