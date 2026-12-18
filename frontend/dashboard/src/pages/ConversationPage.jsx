import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation, useParams } from "react-router";
import STRINGS from "../strings";
import { getConversation, getVisitorConversations, NO_VISITOR } from "../api";
import Timestamp from "../components/Timestamp";
import useRequest from "../useRequest";
import useLiveRefresh from "../useLiveRefresh";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import MessageList, { Sources } from "../components/MessageList";
import Badge from "../components/Badge";
import ModeBadge from "../components/ModeBadge";
import ReplyBox from "../components/ReplyBox";
import ReturnToBot from "../components/ReturnToBot";
import MarkAnswered from "../components/MarkAnswered";
import ConversationsByMode, { visitorLabel } from "../components/ConversationsByMode";
import Icon from "../components/Icon";
import "./Inbox.css";

const T = STRINGS.conversations;
const I = STRINGS.inquiries;
const TONES = { waiting: "warning", answered: "accent", delivered: "success" };
const READ_KEY = "polychat.inbox.seen";

function loadSeen() {
  try {
    const stored = JSON.parse(localStorage.getItem(READ_KEY));
    return stored && typeof stored === "object" && !Array.isArray(stored) ? stored : {};
  } catch {
    return {};
  }
}

function Context({ c, refresh }) {
  const history = useRequest(() => c.visitor_id ? getVisitorConversations(c.visitor_id) : Promise.resolve(null), [c.visitor_id]);
  const dates = [c.messages[0]?.created_at ?? c.started_at, c.messages.at(-1)?.created_at];
  for (const row of history.data?.conversations ?? []) dates.push(row.first_message, row.last_message);
  const activity = dates.filter(Boolean).sort((a, b) => Date.parse(a) - Date.parse(b));
  const lastHandoff = c.messages.findLast((m) => m.reply_kind === "handoff");
  const replies = c.messages.filter((m) => m.role === "assistant" && !m.by_admin);

  return (
    <>
      <section>
        <h2>{visitorLabel(c)}</h2>
        <p className="small muted">{history.data ? "Visitor activity" : "Thread activity"}</p>
        <dl>
          <dt>First activity</dt><dd><Timestamp iso={activity[0]} /></dd>
          <dt>Last activity</dt><dd><Timestamp iso={activity.at(-1)} /></dd>
          <dt>Last handoff</dt><dd>{lastHandoff ? <Timestamp iso={lastHandoff.created_at} /> : "No handoff recorded"}</dd>
        </dl>
        <Link className="link" to={`/conversations/visitors/${c.visitor_id ?? NO_VISITOR}`}>
          {c.visitor_id ? "All activity of this visitor" : "All conversations without a visitor"}
        </Link>
        <details className="inbox-ids">
          <summary>Conversation details</summary>
          <p>{T.visitorId}: {c.visitor_id ?? T.noVisitor}</p>
          <p>{T.session}: {c.session_id}</p>
          <p>{T.startedAt}: <Timestamp iso={c.started_at} /></p>
        </details>
      </section>
      <section aria-labelledby="inquiries-title">
        <h2 id="inquiries-title">{T.inquiriesTitle}</h2>
        {c.inquiries.length === 0 ? <p className="muted">{T.noInquiries}</p> : (
          <ul className="plain-list">
            {c.inquiries.map((i) => (
              <li key={i.inquiry_id}>
                <Link className="link" to={`/inquiries/${i.ledger_id}`}>{i.topic}</Link>{" "}
                <Badge tone={TONES[i.status] ?? "neutral"}>{I.inquiryStatus[i.status] ?? i.status}</Badge>
                {i.created_at && <MarkAnswered conversationId={c.id} inquiry={i} messages={c.messages} onDone={refresh} />}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section>
        <h2>Reply sources</h2>
        {!replies.length && <p className="muted">No bot replies yet</p>}
        {replies.map((reply, index) => (
          <div className="inbox-source" key={reply.id}>
            <strong>Reply {index + 1}</strong> · <Timestamp iso={reply.created_at} />
            <p dir="auto">“{reply.text}”</p>
            {reply.sources?.length ? <Sources sources={reply.sources} /> : <span className="muted">No sources recorded</span>}
          </div>
        ))}
      </section>
    </>
  );
}

function Thread({ id, onRead, onAction }) {
  const request = useRequest(() => getConversation(id), [id]);
  const live = useLiveRefresh(() => getConversation(id), request.data, id);
  const c = live.data;
  const { search } = useLocation();
  const drawer = useRef(null);
  const input = useRef(null);
  const scroller = useRef(null);
  const atEnd = useRef(true);
  const [takingOver, setTakingOver] = useState(false);
  const lastCustomer = c?.messages.findLast((m) => m.role === "user")?.id;
  const latest = c?.messages.at(-1)?.id;

  useEffect(() => {
    const mark = () => {
      if (lastCustomer && document.visibilityState === "visible" && atEnd.current) onRead(id, lastCustomer);
    };
    mark();
    document.addEventListener("visibilitychange", mark);
    return () => document.removeEventListener("visibilitychange", mark);
  }, [id, lastCustomer, onRead]);

  useEffect(() => {
    const el = scroller.current;
    if (el && atEnd.current) el.scrollTop = el.scrollHeight;
  }, [latest]);

  function refresh() {
    setTakingOver(false);
    live.refresh();
    onAction();
  }

  return (
    <>
      <div className="inbox-thread">
        <Link className="inbox-back" to={"/conversations" + search}>Back to conversations</Link>
        <RequestStatus request={request} loadingText={T.conversationLoading} errorText={T.conversationError} />
        {c && (
          <>
            <header className="inbox-head">
              <div>
                <h2>{visitorLabel(c)}</h2>
                <span className="small muted">{T.conversationTitle(id)}</span>{" "}
                <ModeBadge mode={c.mode} />
              </div>
              <div className="inbox-tools">
                <button className="btn btn--small inbox-show" aria-haspopup="dialog" onClick={() => drawer.current.showModal()}><Icon name="info" /> Context</button>
                {c.mode && c.mode !== "human" && (
                  <button className="btn btn--small btn--primary" onClick={() => { setTakingOver(true); input.current.focus(); }}>
                    Take over
                  </button>
                )}
                {c.mode && <ReturnToBot conversationId={c.id} showButton={c.mode !== "bot"} onDone={refresh} />}
              </div>
            </header>
            <section className="inbox-messages" aria-labelledby="messages-title" ref={scroller}
              onScroll={(event) => {
                const el = event.currentTarget;
                atEnd.current = el.scrollHeight - el.clientHeight - el.scrollTop < 40;
                if (atEnd.current && lastCustomer) onRead(id, lastCustomer);
              }}>
              <h2 id="messages-title">{T.messagesTitle(c.messages.length)}</h2>
              <MessageList messages={c.messages} />
              {c.mode === "waiting_human" ? (
                <p className="inbox-attention"><Icon name="clock" /> This visitor is waiting for a team member.</p>
              ) : c.messages.at(-1)?.reply_kind === "error" && (
                <p className="inbox-attention inbox-attention--error">
                  <Icon name="alert" /> The assistant couldn’t answer. Review the question before replying.
                </p>
              )}
            </section>
            {takingOver && <p className="inbox-hint">Send your first reply to take over. Until then the mode stays unchanged.</p>}
            <ReplyBox inputRef={input} conversationId={c.id} onSent={refresh} />
          </>
        )}
      </div>
      {c && <ContextPane c={c} refresh={refresh} drawer={drawer} />}
    </>
  );
}

function ContextPane({ c, refresh, drawer }) {
  return (
    <dialog className="inbox-context" ref={drawer} aria-label="Conversation context">
      <button className="btn btn--small" onClick={() => drawer.current.close()}>Close context</button>
      <Context c={c} refresh={refresh} />
    </dialog>
  );
}

export default function ConversationPage() {
  const { id } = useParams();
  const [seen, setSeen] = useState(loadSeen);
  const [revision, setRevision] = useState(0);
  const markRead = useCallback((key, messageId) => {
    setSeen((current) => current[key] >= messageId ? current : { ...current, [key]: messageId });
  }, []);
  useEffect(() => {
    try { localStorage.setItem(READ_KEY, JSON.stringify(seen)); } catch { /* Session-only in restricted browsers. */ }
  }, [seen]);

  return (
    <>
      <PageTitle>{STRINGS.nav.conversations}</PageTitle>
      <div className="inbox" data-selected={Boolean(id)}>
        <ConversationsByMode selected={id} seen={seen} revision={revision} />
        {id ? <Thread key={id} id={id} onRead={markRead} onAction={() => setRevision((v) => v + 1)} /> : (
          <div className="inbox-empty">
            <Icon name="conversations" size={32} />
            <h2>Select a conversation</h2>
            <p>Customers waiting for a human appear first</p>
          </div>
        )}
      </div>
    </>
  );
}
