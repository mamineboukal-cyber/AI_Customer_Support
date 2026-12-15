import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { listConversations } from "../api";
import { formatDate } from "../format";
import STRINGS from "../strings";
import useRequest from "../useRequest";
import useLiveRefresh from "../useLiveRefresh";
import ModeBadge from "./ModeBadge";

const T = STRINGS.conversations;
const SIZE = 20;
const filters = { waiting_human: "Waiting for a human", human: "With a human", bot: "Bot only" };

export function visitorLabel(row) {
  return row.visitor_id ? `Visitor ${row.visitor_id.slice(0, 4)}` : `Guest · #${row.id}`;
}

function relativeTime(stamp) {
  const minutes = Math.max(0, Math.floor((Date.now() - Date.parse(stamp)) / 60000));
  if (!Number.isFinite(minutes)) return "—";
  if (minutes < 1) return "Now";
  if (minutes < 60) return `${minutes}m ago`;
  if (minutes < 1440) return `${Math.floor(minutes / 60)}h ago`;
  return `${Math.floor(minutes / 1440)}d ago`;
}

export default function ConversationsByMode({ selected, seen, revision }) {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const mode = Object.hasOwn(filters, params.get("mode")) ? params.get("mode") : "";
  const query = params.get("q") ?? "";
  const [draft, setDraft] = useState(query);
  useEffect(() => setDraft(query), [query]);
  const page = Math.max(1, Math.min(1000000, parseInt(params.get("page"), 10) || 1));
  const offset = (page - 1) * SIZE;
  const load = () => listConversations(mode, SIZE, offset, query);
  const key = JSON.stringify([mode, offset, query, revision]);
  const request = useRequest(load, [key]);
  const live = useLiveRefresh(load, request.data, key);
  const data = live.data;

  function path(changes) {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) {
      if (v) next.set(k, v);
      else next.delete(k);
    }
    return "/conversations" + (next.size ? "?" + next : "");
  }

  return (
    <section className="inbox-list" aria-label="Conversation list">
      <header>
        <form role="search" onSubmit={(event) => {
          event.preventDefault();
          navigate(path({ q: draft.trim(), page: null }));
        }}>
          <input aria-label="Search message text" type="search" maxLength={200} value={draft}
            placeholder="Search messages" onChange={(event) => setDraft(event.target.value)} />
          <button className="btn btn--small">Search</button>
        </form>
        <div className="inbox-controls">
          <select aria-label="Conversation status" value={mode}
            onChange={(event) => navigate(path({ mode: event.target.value, page: null }))}>
            <option value="">All</option>
            {Object.entries(filters).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
          <Link to="/conversations/visitors">Visitors</Link>
        </div>
        {query && <Link className="inbox-clear" to={path({ q: null, page: null })}>Clear search</Link>}
      </header>
      <div className="inbox-rows">
        {!data && request.loading && <p>{T.modeLoading}</p>}
        {!data && request.error && (
          <p role={selected ? undefined : "alert"}>{T.modeError(request.error)}{" "}
            <button className="btn btn--small" onClick={request.reload}>Retry list</button>
          </p>
        )}
        {data?.conversations.length === 0 && <p>{page > 1 ? T.beyondEnd : "No matching conversations"}</p>}
        {data?.conversations.map((row) => {
          const active = String(row.id) === selected;
          const unread = row.unread && (seen[row.id] ?? 0) < row.last_customer_id;
          return (
            <Link key={row.id} className="inbox-row" aria-current={active ? "page" : undefined}
              to={`/conversations/${row.id}${params.size ? "?" + params : ""}`}>
              <span className="inbox-line">
                <strong>{visitorLabel(row)}</strong>
                {unread && <span className="inbox-unread" role="img" aria-label="Unread" />}
                <time dateTime={row.last_message_at} title={formatDate(row.last_message_at)}>{relativeTime(row.last_message_at)}</time>
              </span>
              <span className="inbox-preview" dir="auto">{row.preview || "No messages yet"}</span>
              <ModeBadge mode={row.mode} />
            </Link>
          );
        })}
      </div>
      {data && (
        <nav className="inbox-pager" aria-label="Conversation pages">
          {page > 1 && <Link to={path({ page: page === 2 ? null : page - 1 })}>Previous</Link>}
          {data.conversations.length > 0 && <span>{T.pageInfo(offset + 1, offset + data.conversations.length, data.total)}</span>}
          {offset + SIZE < data.total && <Link to={path({ page: page + 1 })}>Next</Link>}
        </nav>
      )}
    </section>
  );
}
