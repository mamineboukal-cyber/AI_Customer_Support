import { Link, useParams } from "react-router";
import STRINGS from "../strings";
import { getReport } from "../api";
import Timestamp from "../components/Timestamp";
import { formatDay, formatWeek } from "../format";
import useRequest from "../useRequest";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import StatCard from "../components/StatCard";
import DailyBarChart from "../components/DailyBarChart";
import WeekComparison from "../components/WeekComparison";

const T = STRINGS.reports;
const TOTALS = ["messages", "errors", "inquiries", "ratings_up", "ratings_down"];

function Gap({ gap }) {
  const ledgerId = gap.ledger_ids?.find((id) => Number.isSafeInteger(id));
  return (
    <article className="theme">
      <h3 className="theme__name">{gap.topic}</h3>
      <p className="muted small">{T.gapCounts(gap.count, gap.conversations)}</p>
      <p>{T.suggestions[gap.suggestion] ?? ""}</p>
      {gap.questions?.length > 0 && (
        <ul className="plain-list">
          {gap.questions.map((q, i) => <li key={i} className="muted">“{q}”</li>)}
        </ul>
      )}
      {ledgerId !== undefined && (
        <p><Link className="link" to={`/inquiries/${ledgerId}`}>{T.openQuestion}</Link></p>
      )}
    </article>
  );
}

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
            {T.weekSpan(formatDay(r.week_start), formatDay(r.week_end), r.time_zone)} <Timestamp iso={r.created_at} label={T.created} />
            <br />
            {T.honesty}
          </p>

          <section className="card" aria-labelledby="comparison-title">
            <h2 className="card__title" id="comparison-title">{T.comparisonTitle}</h2>
            <WeekComparison rows={r.comparison} />
            <p className="muted small">{T.comparisonHelp}</p>
          </section>

          <section className="card" aria-labelledby="gaps-title">
            <h2 className="card__title" id="gaps-title">{T.gapsTitle}</h2>
            {r.top_gaps.length === 0 && <p className="muted">{T.noGaps}</p>}
            {/* the API's order: most frequent first */}
            {r.top_gaps.map((gap) => <Gap key={gap.topic} gap={gap} />)}
            <p className="card__foot"><Link className="foot-link" to="/knowledge-gaps">{T.allGaps}</Link></p>
          </section>

          <section className="card" aria-labelledby="improved-title">
            <h2 className="card__title" id="improved-title">{T.improvedTitle}</h2>
            {r.improved.length === 0 ? (
              <p className="muted">{T.noImproved}</p>
            ) : (
              <ul className="plain-list" aria-label={T.improvedTitle}>
                {r.improved.map((item) => (
                  <li key={item.topic}>
                    {item.topic}{" "}
                    <span className="muted small">
                      {item.saved_answer ? T.improvedSaved(item.previous_count) : T.improvedQuiet(item.previous_count)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="card" aria-labelledby="totals-title">
            <h2 className="card__title" id="totals-title">{T.totalsTitle}</h2>
            <div className="stats">
              {TOTALS.filter((key) => key in r.totals).map((key) => (
                <StatCard key={key} label={T.totals[key]} value={r.totals[key]} />
              ))}
            </div>
          </section>

          <section className="card" aria-labelledby="chart-title">
            <h2 className="card__title" id="chart-title">{T.chartTitle}</h2>
            <DailyBarChart days={r.inquiries_per_day} />
          </section>
        </>
      )}
    </>
  );
}
