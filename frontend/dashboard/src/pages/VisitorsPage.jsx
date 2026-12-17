import { Link, useSearchParams } from "react-router";
import STRINGS from "../strings";
import { listVisitors, NO_VISITOR } from "../api";
import Timestamp from "../components/Timestamp";
import { formatNumber } from "../format";
import useRequest from "../useRequest";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import EmptyState from "../components/EmptyState";

const T = STRINGS.conversations;
export const PAGE_SIZE = 20; // the API's default limit (it allows 1 to 100)

function pageFrom(params) {
  const page = Number(params.get("page"));
  return Number.isSafeInteger(page) && page > 0 ? page : 1;
}

export default function VisitorsPage() {
  const [params] = useSearchParams();
  const page = pageFrom(params);
  const offset = (page - 1) * PAGE_SIZE;
  const request = useRequest(() => listVisitors(PAGE_SIZE, offset), [offset]);
  const data = request.data;
  const visitors = data?.visitors;
  const hasAnonymous = visitors?.some((v) => v.id === null);

  return (
    <>
      <PageTitle>{T.visitorsLabel}</PageTitle>
      <p className="page__intro">{T.intro}</p>

      <Link className="back" to="/conversations">Back to inbox</Link>
      <section className="card" aria-labelledby="visitors-title" aria-busy={request.loading}>
        <div className="card__head">
          <h2 className="card__title" id="visitors-title">{T.visitorsLabel}</h2>
          {data && visitors.length > 0 && (
            <span className="muted">{T.pageInfo(offset + 1, offset + visitors.length, data.total)}</span>
          )}
        </div>
        <RequestStatus request={request} loadingText={T.visitorsLoading} errorText={T.visitorsError} />

        {visitors && visitors.length === 0 && (
          <EmptyState icon="conversations">
            {page > 1 ? (
              <p className="muted">
                {T.beyondEnd} <Link className="link" to="/conversations/visitors">{T.firstPage}</Link>
              </p>
            ) : (
              <p className="muted">{T.noVisitors}</p>
            )}
          </EmptyState>
        )}
        {visitors && visitors.length > 0 && (
          <table className="table" aria-label={T.visitorsLabel}>
            <thead>
              <tr>
                <th scope="col">{T.colVisitor}</th>
                <th scope="col" className="num">{T.colConversations}</th>
                <th scope="col" className="num">{T.colMessages}</th>
                <th scope="col" className="num">{T.colHandoffs}</th>
                <th scope="col" className="num">{T.colInquiries}</th>
                <th scope="col">{T.colFirstActivity}</th>
                <th scope="col">{T.colLastActivity}</th>
              </tr>
            </thead>
            <tbody>
              {visitors.map((v) => (
                <tr key={v.id ?? NO_VISITOR}>
                  <td>
                    {v.id === null ? (
                      <Link to={`/conversations/visitors/${NO_VISITOR}`}>{T.noVisitorGroup}</Link>
                    ) : (
                      <Link className="mono" to={`/conversations/visitors/${v.id}`} title={v.id}>
                        {T.visitorShort(v.id)}
                      </Link>
                    )}
                  </td>
                  <td className="num">{formatNumber(v.conversations)}</td>
                  <td className="num">{formatNumber(v.messages)}</td>
                  <td className="num">{formatNumber(v.handoffs)}</td>
                  <td className="num">{formatNumber(v.inquiries)}</td>
                  <td><Timestamp iso={v.first_activity} /></td>
                  <td><Timestamp iso={v.last_activity} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {hasAnonymous && <p className="muted small">{T.noVisitorHelp}</p>}

        {data && (page > 1 || offset + visitors.length < data.total) && (
          <nav className="pager" aria-label={T.pageLabel}>
            {page > 1 ? (
              <Link className="btn btn--small" to={page === 2 ? "/conversations/visitors" : `/conversations/visitors?page=${page - 1}`}>
                {STRINGS.common.previous}
              </Link>
            ) : (
              <span />
            )}
            {offset + visitors.length < data.total && (
              <Link className="btn btn--small" to={`/conversations/visitors?page=${page + 1}`}>
                {STRINGS.common.next}
              </Link>
            )}
          </nav>
        )}
      </section>
    </>
  );
}
