import { useId, useRef, useState } from "react";
import { Link } from "react-router";
import STRINGS from "../strings";
import { answerInquiry } from "../api";
import Badge from "./Badge";
import ConfirmDialog from "./ConfirmDialog";
import Notice from "./Notice";
import { SavedAnswerCounter } from "./SavedAnswerDialogs";

const T = STRINGS.inquiries;
const C = STRINGS.common;
const TONES = { delivered: "success", not_covered: "warning", failed: "danger", skipped: "neutral" };

// POST /admin/inquiries/{id}/answer behind a confirmation. `onDone` reloads the
// question afterwards (also after an error: the server may have done part of it).
export default function AnswerForm({ question, onDone }) {
  const [text, setText] = useState("");
  const [save, setSave] = useState(false); // also save to the knowledge base (unticked by default)
  const [confirming, setConfirming] = useState(false);
  const [sending, setSending] = useState(false);
  const [result, setResult] = useState(null); // the server's answer to the last send
  const [error, setError] = useState(null); // {text, maybe}
  const busy = useRef(false); // blocks a second click before React re-renders
  const fieldId = useId();
  const saveId = useId();
  const n = question.waiting;

  async function send() {
    if (busy.current) return;
    busy.current = true;
    setSending(true);
    setError(null);
    setResult(null);
    try {
      const data = await answerInquiry(question.id, text, save);
      setResult(data);
      setText("");
      setSave(false);
    } catch (e) {
      // no HTTP status (network) or a server error: it may have sent some replies
      setError({ text: T.answerError(e.message), maybe: e.status === null || e.status >= 500 });
    } finally {
      busy.current = false;
      setSending(false);
      setConfirming(false);
      onDone();
    }
  }

  return (
    <section className="card answer" aria-labelledby="answer-title">
      <h2 className="card__title" id="answer-title">{T.answerTitle}</h2>
      {n > 0 ? (
        <>
          <label htmlFor={fieldId} className="field__label">{T.answerLabel}</label>
          <p className="muted small">{T.answerHint}</p>
          <textarea
            id={fieldId}
            dir="auto"
            rows={4}
            value={text}
            onChange={(e) => setText(e.target.value)}
            disabled={sending}
          />
          <div className="check">
            <input
              type="checkbox"
              id={saveId}
              checked={save}
              onChange={(e) => setSave(e.target.checked)}
              disabled={sending}
              aria-describedby={`${saveId}-help`}
            />
            <div>
              <label htmlFor={saveId} className="check__label">{T.saveLabel}</label>
              <p className="muted small" id={`${saveId}-help`}>{T.saveHelp}</p>
              {save && <p className="small"><SavedAnswerCounter text={text} /></p>}
            </div>
          </div>
          <div className="actions-row">
            <button
              type="button"
              className="btn btn--primary"
              disabled={sending || !text.trim()}
              onClick={() => setConfirming(true)}
            >
              {T.send}
            </button>
            {sending && <span className="muted" role="status">{T.sending}</span>}
          </div>
        </>
      ) : (
        <p className="muted">{T.answerNobody}</p>
      )}

      {error && (
        <Notice kind="error">
          {error.text}
          {error.maybe && <> {T.answerMaybe}</>}
        </Notice>
      )}
      {result && (
        <div className="result">
          <Notice kind={result.delivered === result.total ? "success" : "info"}>
            {T.answerResult(result.delivered, result.total)}
          </Notice>
          {result.saved_to_knowledge === true && <Notice kind="success">{T.answerSaved}</Notice>}
          {result.saved_to_knowledge !== true && result.save_skipped_reason && (
            <Notice kind="info">{T.answerNotSaved(result.save_skipped_reason)}</Notice>
          )}
          <ul className="results">
            {result.results.map((r) => (
              <li key={r.inquiry_id}>
                <Link className="link" to={`/conversations/${r.conversation_id}`}>
                  {T.conversationLink(r.conversation_id)}
                </Link>{" "}
                <Badge tone={TONES[r.status] ?? "neutral"}>{T.resultStatus[r.status] ?? r.status}</Badge>
                {r.reply && <p className="small"><strong>{T.resultReply}:</strong> <span className="pre" dir="auto">{r.reply}</span></p>}
                {r.reason && <p className="small"><strong>{T.resultReason}:</strong> {r.reason}</p>}
              </li>
            ))}
          </ul>
        </div>
      )}

      {confirming && (
        <ConfirmDialog
          title={T.confirmSendTitle}
          confirmLabel={sending ? STRINGS.common.sending : T.confirmSend(n)}
          cancelLabel={C.cancel}
          confirmTone="primary"
          busy={sending}
          onConfirm={send}
          onCancel={() => setConfirming(false)}
        >
          <p>{T.confirmSendText(n)}</p>
          <p className="muted">{T.confirmSendGuard}</p>
          <blockquote className="topic pre">{text}</blockquote>
          <p className={save ? "confirm-save confirm-save--yes" : "confirm-save"}>
            {save ? T.confirmSaveYes : T.confirmSaveNo}
          </p>
        </ConfirmDialog>
      )}
    </section>
  );
}
