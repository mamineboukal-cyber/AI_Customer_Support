import STRINGS from "../strings";

const timeFormat = new Intl.DateTimeFormat(STRINGS.locale, {
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

// One chat bubble plus a small "sender · time" line under it.
// The text is a normal React child, so HTML in a reply is shown as text.
// dir="auto" lets the browser pick left-to-right or right-to-left per message.
// A handoff or error reply from the server looks different (data-kind, see
// app.css) but adds no text: the reply itself already says what happened.
// The first bubble (greeting) shows the welcome setting.
export default function Message({ message, botName = STRINGS.botName, welcome = STRINGS.greeting }) {
  const fromUser = message.role === "user";
  const sender = fromUser ? STRINGS.you : message.byAdmin ? STRINGS.supportTeam : botName;
  const kind = !fromUser && (message.kind === "handoff" || message.kind === "error") ? message.kind : null;

  return (
    <li
      className={`message ${fromUser ? "message-user" : "message-bot"}`}
      {...(kind ? { "data-kind": kind } : {})}
    >
      <p className="bubble" dir="auto">
        {message.greeting ? welcome : message.text}
      </p>
      <span className="message-meta">
        {sender} · {timeFormat.format(new Date(message.time))}
      </span>
    </li>
  );
}
