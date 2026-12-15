import STRINGS from "../strings";
import { formatDate, formatScore } from "../format";
import Badge from "./Badge";

const M = STRINGS.messages;
const KIND_TONES = { normal: "neutral", inquiry: "warning", handoff: "danger", error: "danger" };
const RATING_TONES = { up: "success", down: "danger" };

// What the bot was given before a reply (newer servers), folded by default: each
// passage or product with its kind, its search and its scores.
export function Sources({ sources }) {
  return (
    <details className="sources">
      <summary className="sources__summary">{M.sources(sources.length)}</summary>
      <ol className="sources__list" aria-label={M.sourcesLabel}>
        {sources.map((source, index) => {
          const similarity = formatScore(source.similarity, 2);
          const score = formatScore(source.score, 4);
          return (
            <li key={index} className="source">
              <div className="source__meta">
                <Badge tone={source.kind === "product" ? "accent" : "neutral"}>
                  {M.sourceKinds[source.kind] ?? source.kind}
                </Badge>
                {source.name && <strong>{source.name}</strong>}
                {similarity && <span>{M.similarity(similarity)}</span>}
                {score && <span>{M.score(score)}</span>}
              </div>
              {source.query && <p className="source__query">{M.searchedFor(source.query)}</p>}
              <p className="source__text">{source.content}</p>
            </li>
          );
        })}
      </ol>
      <p className="muted small">{M.sourcesNote}</p>
    </details>
  );
}

// Messages in the order given, each with who wrote it, its time, and the reply kind
// when the API sends one and it is not "normal" (a normal answer needs no badge).
// A message with by_admin true is labelled "Admin". A bot reply also shows the
// customer's rating and, folded, its sources, when the server sends them.
//  `triggeredLabel`: the text for a message whose
// triggered_inquiry is true (inquiry detail only). showAdminNote: false when the page
// gives that note elsewhere (the inquiry detail puts it in an info tip).
export default function MessageList({ messages, triggeredLabel, showAdminNote = true }) {
  if (messages.length === 0) return <p className="muted">{M.empty}</p>;
  // An older server sends no by_admin: then an admin answer cannot be told from the bot, so say so.
  const knowsAdmin = messages.some((m) => typeof m.by_admin === "boolean");
  return (
    <>
      <ol className="messages">
        {messages.map((m, index) => {
          const marked = triggeredLabel && m.triggered_inquiry === true;
          return (
            <li
              key={m.id ?? index}
              data-sender={m.by_admin ? "admin" : m.role}
              data-kind={m.reply_kind}
              className={`message message--${m.role}${marked ? " message--marked" : ""}`}
            >
              <div className="message__meta">
                <strong>
                  {m.by_admin === true ? <Badge tone="accent">{M.adminLabel}</Badge> : (M.roles[m.role] ?? m.role)}
                </strong>
                {m.reply_kind && m.reply_kind !== "normal" && (
                  <Badge tone={KIND_TONES[m.reply_kind] ?? "neutral"}>
                    {M.replyKinds[m.reply_kind] ?? m.reply_kind}
                  </Badge>
                )}
                {marked && <Badge tone="accent">{triggeredLabel}</Badge>}
                {RATING_TONES[m.rating] && (
                  <Badge tone={RATING_TONES[m.rating]} title={M.ratingTitles[m.rating]}>
                    {M.ratings[m.rating]}
                  </Badge>
                )}
                <time dateTime={m.created_at}>{formatDate(m.created_at)}</time>
              </div>
              <p className="message__text" dir="auto">{m.text}</p>
              {Array.isArray(m.sources) && m.sources.length > 0 && <Sources sources={m.sources} />}
            </li>
          );
        })}
      </ol>
      {showAdminNote && !knowsAdmin && <p className="muted small">{M.adminNote}</p>}
    </>
  );
}
