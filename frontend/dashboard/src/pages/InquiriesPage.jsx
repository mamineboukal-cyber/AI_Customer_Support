import { useMemo } from "react";
import { Link, useSearchParams } from "react-router";
import STRINGS from "../strings";
import { listInquiries } from "../api";
import Timestamp from "../components/Timestamp";
import { formatNumber } from "../format";
import useRequest from "../useRequest";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import EmptyState from "../components/EmptyState";
import QuestionStatus from "../components/QuestionStatus";

const T = STRINGS.inquiries;

// "waiting" and "all" are the API's own filter (?status=). The four question statuses
// are applied here, on the "all" list, because the API has no filter for them.
const SHOW = ["waiting", "all", "pending", "reviewed", "resolved", "ignored"];
const SORTS = ["newest", "waiting"];

function time(iso) {
  const t = Date.parse(iso ?? "");
  return Number.isNaN(t) ? -Infinity : t;
}

export default function InquiriesPage() {
  const [params, setParams] = useSearchParams();
  const show = SHOW.includes(params.get("show")) ? params.get("show") : "waiting";
  const sort = SORTS.includes(params.get("sort")) ? params.get("sort") : "newest";
  const apiStatus = show === "waiting" ? "waiting" : "all";
  const request = useRequest(() => listInquiries(apiStatus), [apiStatus]);

  const rows = useMemo(() => {
    if (!request.data) return null;
    let list = request.data;
    if (show !== "waiting" && show !== "all") list = list.filter((q) => q.status === show);
    if (sort === "newest") {
      // newest activity first; the API's own order is "most waiting first"
      list = [...list].sort((a, b) => time(b.last_asked) - time(a.last_asked) || b.id - a.id);
    }
    return list;
  }, [request.data, show, sort]);

  function change(key, value) {
    const next = new URLSearchParams(params);
    next.set(key, value);
    setParams(next); // a new history entry: the back button returns to the previous filter
  }

  return (
    <>
      <PageTitle>{STRINGS.nav.inquiries}</PageTitle>
      <p className="page__intro">{T.intro}</p>

      <section className="card" aria-labelledby="inquiries-title" aria-busy={request.loading}>
        <div className="card__head">
          <h2 className="card__title" id="inquiries-title">{T.tableLabel}</h2>
          {rows && <span className="muted">{T.count(rows.length)}</span>}
        </div>
        <div className="toolbar">
          <label>
            {T.showLabel}{" "}
            <select value={show} onChange={(e) => change("show", e.target.value)}>
              {SHOW.map((key) => (
                <option key={key} value={key}>{T.show[key]}</option>
              ))}
            </select>
          </label>
          <label>
            {T.sortLabel}{" "}
            <select value={sort} onChange={(e) => change("sort", e.target.value)}>
              {SORTS.map((key) => (
                <option key={key} value={key}>{T.sort[key]}</option>
              ))}
            </select>
          </label>
        </div>

        <RequestStatus request={request} loadingText={T.loading} errorText={T.loadError} />

        {rows && rows.length === 0 && (
          <EmptyState icon={show === "waiting" ? "check" : "inbox"}>
            <p className="muted">{show === "waiting" ? T.emptyWaiting : T.emptyFiltered}</p>
          </EmptyState>
        )}
        {rows && rows.length > 0 && (
          <table className="table" aria-label={T.tableLabel}>
            <thead>
              <tr>
                <th scope="col">{T.colQuestion}</th>
                <th scope="col">{T.colStatus}</th>
                <th scope="col" className="num">{T.colWaiting}</th>
                <th scope="col" className="num">{T.colFrequency}</th>
                <th scope="col">{T.colFirst}</th>
                <th scope="col">{T.colLast}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((q) => (
                <tr key={q.id}>
                  <td><Link to={`/inquiries/${q.id}`}>{q.topic}</Link></td>
                  <td><QuestionStatus status={q.status} /></td>
                  <td className="num">{formatNumber(q.waiting)}</td>
                  <td className="num">{formatNumber(q.frequency)}</td>
                  <td><Timestamp iso={q.first_asked} /></td>
                  <td><Timestamp iso={q.last_asked} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </>
  );
}
