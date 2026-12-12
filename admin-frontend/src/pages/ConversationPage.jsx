import { Link, useParams } from "react-router";
import STRINGS from "../strings";
import { getConversation, NO_VISITOR } from "../api";
import { formatDate } from "../format";
import useRequest from "../useRequest";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import Facts from "../components/Facts";
import MessageList from "../components/MessageList";
import Badge from "../components/Badge";
import ModeBadge from "../components/ModeBadge";
import ReplyBox from "../components/ReplyBox";
import ReturnToBot from "../components/ReturnToBot";
import MarkAnswered from "../components/MarkAnswered";
import useLiveRefresh from "../useLiveRefresh";

const T = STRINGS.conversations;
const I = STRINGS.inquiries;
const TONES = { waiting: "warning", answered: "danger", delivered: "success" };

// /conversations/:id: every message in order, and the inquiries raised in it, with a reply
// box and "Return to bot" for the handoff. Refreshes itself every few seconds.
export default function ConversationPage() {
  const { id } = useParams();
  const request = useRequest(() => getConversation(id), [id]);
  // The first load shows the loading state; later refreshes are silent.
  const live = useLiveRefresh(() => getConversation(id), request.data, id);
  const c = live.data;
  const refresh = live.refresh;
  const visitorPath = c ? `/conversations/visitors/${c.visitor_id ?? NO_VISITOR}` : "/conversations";

  return (
    <>
      <Link className="back" to={visitorPath}>
        ← {!c ? T.back : c.visitor_id ? T.backToVisitor : T.backToAnonymous}
      </Link>
      <PageTitle>{T.conversationTitle(id)}</PageTitle>
      <RequestStatus request={request} loadingText={T.conversationLoading} errorText={T.conversationError} />

      {c && (
        <>
          <section className="card" aria-label={T.conversationTitle(id)}>
            <Facts
              items={[
                [T.visitor, c.visitor_id ? (
                  <Link className="link mono" to={visitorPath}>{c.visitor_id}</Link>
                ) : (
                  <Link className="link" to={visitorPath}>{T.noVisitor}</Link>
                )],
                [T.session, <span className="mono">{c.session_id}</span>],
                [T.startedAt, formatDate(c.started_at)],
                ...(c.mode ? [[T.mode, <ModeBadge mode={c.mode} />]] : []),
              ]}
            />
            {c.mode && <ReturnToBot conversationId={c.id} showButton={c.mode !== "bot"} onDone={refresh} />}
          </section>

          <section className="card" aria-labelledby="inquiries-title" role="region">
            <h2 className="card__title" id="inquiries-title">{T.inquiriesTitle}</h2>
            {c.inquiries.length === 0 ? (
              <p className="muted">{T.noInquiries}</p>
            ) : (
              <ul className="plain-list">
                {c.inquiries.map((i) => (
                  <li key={i.inquiry_id}>
                    <Link className="link" to={`/inquiries/${i.ledger_id}`}>{i.topic}</Link>{" "}
                    <Badge tone={TONES[i.status] ?? "neutral"}>{I.inquiryStatus[i.status] ?? i.status}</Badge>
                    {/* an older server sends no created_at: then the action is not offered */}
                    {i.created_at && (
                      <MarkAnswered conversationId={c.id} inquiry={i} messages={c.messages} onDone={refresh} />
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="card" aria-labelledby="messages-title">
            <h2 className="card__title" id="messages-title">{T.messagesTitle(c.messages.length)}</h2>
            <MessageList messages={c.messages} />
          </section>

          <ReplyBox conversationId={c.id} onSent={refresh} />
        </>
      )}
    </>
  );
}
