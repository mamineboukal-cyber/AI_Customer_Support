import { Link } from "react-router";
import STRINGS from "../strings";
import { listReports } from "../api";
import { formatDate, formatNumber, formatWeek } from "../format";
import useRequest from "../useRequest";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import EmptyState from "../components/EmptyState";
import { formatRate } from "../components/WeekComparison";

const T = STRINGS.reports;

export default function ReportsPage() {
  // The server makes the last finished week's report when this list is first asked.
  const request = useRequest(listReports, []);
  const reports = request.data;

  return (
    <>
      <PageTitle>{STRINGS.nav.reports}</PageTitle>
      <p className="page__intro">
        {T.intro} {T.honesty}
      </p>

      <section className="card" aria-labelledby="reports-title" aria-busy={request.loading}>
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
          <table className="table" aria-label={T.listTitle}>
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
              {/* the API's order: newest week first */}
              {reports.map((r) => {
                const old = r.conversations === null || r.conversations === undefined;
                return (
                  <tr key={r.id}>
                    <td>
                      <Link to={`/reports/${r.id}`}>{T.weekLink(formatWeek(r.week_start, r.week_end))}</Link>
                      <div className="muted small">{old ? T.oldFormat : formatDate(r.created_at)}</div>
                    </td>
                    <td className="num">{formatNumber(r.conversations)}</td>
                    <td className="num">{formatNumber(r.handoffs)}</td>
                    <td className="num">{old ? "—" : formatRate(r.satisfaction)}</td>
                    <td>{r.top_gap ?? "—"}</td>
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
