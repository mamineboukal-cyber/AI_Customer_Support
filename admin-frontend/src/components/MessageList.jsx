import STRINGS from "../strings";
import { formatDate } from "../format";
import Badge from "./Badge";

const M = STRINGS.messages;
const KIND_TONES = { normal: "neutral", inquiry: "warning", handoff: "danger", error: "danger" };

// Messages in the order given, each with who wrote it, its time, and the reply kind
// when the API sends one and it is not "normal" (a normal answer needs no badge).
// A message with by_admin true is labelled "Admin".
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
                <time dateTime={m.created_at}>{formatDate(m.created_at)}</time>
              </div>
              <p className="message__text">{m.text}</p>
            </li>
          );
        })}
      </ol>
      {showAdminNote && !knowsAdmin && <p className="muted small">{M.adminNote}</p>}
    </>
  );
}
