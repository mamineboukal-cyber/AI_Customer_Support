import { Link, useParams } from "react-router";
import STRINGS from "../strings";
import { getReport } from "../api";
import { formatDate, formatDay, formatWeek } from "../format";
import useRequest from "../useRequest";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import StatCard from "../components/StatCard";
import DailyBarChart from "../components/DailyBarChart";

const T = STRINGS.reports;
const TOTALS = ["conversations", "messages", "handoffs", "errors", "inquiries", "questions", "customers_waiting"];

export default function ReportPage() {
  const { id } = useParams();
  const request = useRequest(() => getReport(id), [id]);
  const r = request.data;

  return (
    <>
      <Link className="back" to="/reports">← {T.back}</Link>
      <PageTitle>{r ? T.detailTitle(formatWeek(r.week_start, r.week_end)) : STRINGS.nav.reports}</PageTitle>
      <RequestStatus request={request} loadingText={T.detailLoading} errorText={T.detailError} />

      {r && (
        <>
          <p className="page__intro">
            {T.weekSpan(formatDay(r.week_start), formatDay(r.week_end), r.time_zone)} {T.created(formatDate(r.created_at))}
            <br />
            {T.honesty}
          </p>

          <section className="card" aria-labelledby="totals-title">
            <h2 className="card__title" id="totals-title">{T.totalsTitle}</h2>
            <div className="stats">
              {TOTALS.filter((key) => key in r.totals).map((key) => (
                <StatCard key={key} label={T.totals[key]} value={r.totals[key]} />
              ))}
            </div>
            <p className="muted small">{T.totalsHelp}</p>
          </section>

          <section className="card" aria-labelledby="chart-title">
            <h2 className="card__title" id="chart-title">{T.chartTitle}</h2>
            <DailyBarChart days={r.inquiries_per_day} />
          </section>

          <section className="card" aria-labelledby="themes-title">
            <h2 className="card__title" id="themes-title">{T.themesTitle(r.groups.length)}</h2>
            {r.groups.length === 0 && <p className="muted">{T.noThemes}</p>}
            {/* the API's order: most asked first, "Other" last */}
            {r.groups.map((g) => (
              <article key={g.theme} className="theme">
                <h3 className="theme__name">{g.theme}</h3>
                <p className="muted small">{T.themeCounts(g.questions, g.inquiries, g.customers_waiting)}</p>
                <ul className="plain-list">
                  {(g.items ?? []).map((item) => (
                    <li key={item.id}>
                      {Number.isSafeInteger(item.id) ? (
                        <Link className="link" to={`/inquiries/${item.id}`}>{item.topic}</Link>
                      ) : (
                        item.topic
                      )}{" "}
                      <span className="muted small">{T.itemInquiries(item.inquiries)}</span>
                    </li>
                  ))}
                </ul>
              </article>
            ))}
          </section>
        </>
      )}
    </>
  );
}
