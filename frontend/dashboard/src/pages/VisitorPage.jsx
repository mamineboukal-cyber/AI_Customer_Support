import { Link, useParams } from "react-router";
import STRINGS from "../strings";
import { getVisitorConversations, NO_VISITOR } from "../api";
import Timestamp from "../components/Timestamp";
import { formatNumber } from "../format";
import useRequest from "../useRequest";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import ModeBadge from "../components/ModeBadge";
import EmptyState from "../components/EmptyState";

const T = STRINGS.conversations;

// /conversations/visitors/:visitorId: one visitor's conversations, newest first
// (the API's order). The id "null" is the group of conversations without a visitor.
export default function VisitorPage() {
  const { visitorId } = useParams();
  const anonymous = visitorId === NO_VISITOR;
  const request = useRequest(() => getVisitorConversations(visitorId), [visitorId]);
  const list = request.data?.conversations;

  return (
    <>
      <Link className="back" to="/conversations">← {T.back}</Link>
      <PageTitle>{anonymous ? T.noVisitorTitle : T.visitorTitle(visitorId)}</PageTitle>
      <p className="page__intro">
        {anonymous ? T.noVisitorHelp : <>{T.visitorId}: <span className="mono">{visitorId}</span></>}
      </p>

      <section className="card" aria-labelledby="conversations-title" aria-busy={request.loading}>
        <div className="card__head">
          <h2 className="card__title" id="conversations-title">{T.conversationsLabel}</h2>
          {list && <span className="muted">{T.conversationsCount(list.length)}</span>}
        </div>
        <RequestStatus request={request} loadingText={T.visitorLoading} errorText={T.visitorError} />
        {list && list.length === 0 && (
          <EmptyState icon="conversations">
            <p className="muted">{anonymous ? T.noAnonymous : T.noConversations}</p>
          </EmptyState>
        )}
        {list && list.length > 0 && (
          <table className="table" aria-label={T.conversationsLabel}>
            <thead>
              <tr>
                <th scope="col">{T.colConversation}</th>
                <th scope="col">{T.colPreview}</th>
                <th scope="col" className="num">{T.colMessages}</th>
                <th scope="col" className="num">{T.colHandoffs}</th>
                <th scope="col" className="num">{T.colInquiries}</th>
                <th scope="col">{T.colFirstMessage}</th>
                <th scope="col">{T.colLastMessage}</th>
              </tr>
            </thead>
            <tbody>
              {list.map((c) => (
                <tr key={c.id}>
                  <td>
                  <Link to={`/conversations/${c.id}`}>{T.conversationLink(c.id)}</Link>
                  <span className="mode-inline"><ModeBadge mode={c.mode} /></span>
                </td>
                  <td dir="auto">{c.preview ?? <span className="muted">{T.noPreview}</span>}</td>
                  <td className="num">{formatNumber(c.messages)}</td>
                  <td className="num">{formatNumber(c.handoffs)}</td>
                  <td className="num">{formatNumber(c.inquiries)}</td>
                  <td><Timestamp iso={c.first_message} /></td>
                  <td><Timestamp iso={c.last_message} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </>
  );
}
