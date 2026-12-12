import { Link } from "react-router";
import STRINGS from "../strings";
import { listConversations } from "../api";
import { formatDate, formatNumber } from "../format";
import useRequest from "../useRequest";
import RequestStatus from "./RequestStatus";
import EmptyState from "./EmptyState";
import ModeBadge from "./ModeBadge";

const T = STRINGS.conversations;

// The conversations in one mode (GET /admin/conversations), newest message first.
// `pageTo(n)` gives the link to page n.
export default function ConversationsByMode({ mode, page, pageSize, pageTo }) {
  const offset = (page - 1) * pageSize;
  const request = useRequest(() => listConversations(mode, pageSize, offset), [mode, offset]);
  const data = request.data;
  const list = data?.conversations;

  return (
    <>
      {data && list.length > 0 && (
        <p className="muted">{T.pageInfo(offset + 1, offset + list.length, data.total)}</p>
      )}
      <RequestStatus request={request} loadingText={T.modeLoading} errorText={T.modeError} />
      {list && list.length === 0 && (
        <EmptyState icon="conversations">
          <p className="muted">{page > 1 ? T.beyondEnd : T.noModeConversations}</p>
        </EmptyState>
      )}
      {list && list.length > 0 && (
        <table className="table" aria-label={T.modes[mode]}>
          <thead>
            <tr>
              <th scope="col">{T.colConversation}</th>
              <th scope="col">{T.colPreview}</th>
              <th scope="col" className="num">{T.colMessages}</th>
              <th scope="col">{T.colLastMessageAt}</th>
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
                <td>{formatDate(c.last_message_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {data && (page > 1 || offset + list.length < data.total) && (
        <nav className="pager" aria-label={T.pageLabel}>
          {page > 1 ? (
            <Link className="btn btn--small" to={pageTo(page - 1)}>{STRINGS.common.previous}</Link>
          ) : (
            <span />
          )}
          {offset + list.length < data.total && (
            <Link className="btn btn--small" to={pageTo(page + 1)}>{STRINGS.common.next}</Link>
          )}
        </nav>
      )}
    </>
  );
}
