import { useId, useRef, useState } from "react";
import STRINGS from "../strings";
import { sendAdminMessage } from "../api";
import { serverLength } from "../settingsFields";
import Icon from "./Icon";
import Notice from "./Notice";

const T = STRINGS.conversations;
export const REPLY_MAX_LENGTH = 2000; // the server's limit for a message

// A message to the customer, sent as the support team. No confirmation. The text stays
// when the server refuses it; on success it is cleared and `onSent` reloads the page.
export default function ReplyBox({ conversationId, onSent, inputRef }) {
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const [sent, setSent] = useState(false);
  const busy = useRef(false);
  const fieldId = useId();
  const n = serverLength(text);
  const over = n > REPLY_MAX_LENGTH;

  async function send() {
    if (busy.current || n === 0) return;
    busy.current = true;
    setSending(true);
    setError(null);
    setSent(false);
    try {
      await sendAdminMessage(conversationId, text);
      setText("");
      setSent(true);
      onSent();
    } catch (e) {
      setError(T.sendError(e.message));
    } finally {
      busy.current = false;
      setSending(false);
    }
  }

  return (
    <section className="card answer" aria-labelledby="reply-title">
      <h2 className="card__title" id="reply-title">{T.replyTitle}</h2>
      <label htmlFor={fieldId} className="field__label">{T.replyLabel}</label>
      <p className="muted small" title={T.replyHint}>Sending a reply pauses the bot for up to 30 minutes.</p>
      <div className="reply-field">
        <textarea ref={inputRef} placeholder="Reply as the support team" dir="auto" id={fieldId} rows={3} value={text} onChange={(e) => setText(e.target.value)} disabled={sending} />
        <div className="field__foot">
        <span className={over ? "counter counter--over" : "counter"} aria-live="polite">
          {T.replyCounter(n, REPLY_MAX_LENGTH)}
          {over && <> ({T.replyOver})</>}
        </span>
        </div>
      </div>
      <div className="actions-row">
        <button type="button" className="btn btn--primary" onClick={send} disabled={sending || !text.trim() || over}>
          {sending ? T.sending : T.send} <Icon name="send" size={16} />
        </button>
      </div>
      {error && <Notice kind="error" onDismiss={() => setError(null)}>{error}</Notice>}
      {sent && !error && <Notice kind="success" onDismiss={() => setSent(false)}>{T.sent}</Notice>}
    </section>
  );
}
