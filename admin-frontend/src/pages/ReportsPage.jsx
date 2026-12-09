import { Link } from "react-router";
import STRINGS from "../strings";
import { listReports } from "../api";
import { formatDate, formatNumber, formatWeek } from "../format";
import useRequest from "../useRequest";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import EmptyState from "../components/EmptyState";
import GenerateReport from "../components/GenerateReport";

const T = STRINGS.reports;

export default function ReportsPage() {
  const request = useRequest(listReports, []);
  const reports = request.data;

  return (
    <>
      <PageTitle>{STRINGS.nav.reports}</PageTitle>
      <p className="page__intro">
        {T.intro} {T.honesty}
      </p>

      <GenerateReport existing={(reports ?? []).map((r) => r.week_start)} onDone={request.reload} />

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
                <th scope="col" className="num">{T.colThemes}</th>
                <th scope="col" className="num">{T.colInquiries}</th>
                <th scope="col">{T.colCreated}</th>
              </tr>
            </thead>
            <tbody>
              {/* the API's order: newest week first */}
              {reports.map((r) => (
                <tr key={r.id}>
                  <td><Link to={`/reports/${r.id}`}>{T.weekLink(formatWeek(r.week_start, r.week_end))}</Link></td>
                  <td className="num">{formatNumber(r.groups)}</td>
                  <td className="num">{formatNumber(r.inquiries)}</td>
                  <td>{formatDate(r.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </>
  );
}
