import { useRef, useState } from "react";
import STRINGS from "../strings";
import { markInquiryAnswered } from "../api";
import Notice from "./Notice";

const T = STRINGS.conversations;

// "Mark as answered" for one waiting inquiry of the conversation: the team answered the
// question here, in the chat. The server takes the team's latest message (sent after the
// inquiry was raised) as the answer. Without such a message the button is off and says
// why; the server checks again.
export default function MarkAnswered({ conversationId, inquiry, messages, onDone }) {
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState(null); // {kind, text}
  const lock = useRef(false);
  const raised = Date.parse(inquiry.created_at);
  const replied = messages.some(
    (m) => m.by_admin === true && !(Date.parse(m.created_at) <= raised),
  );

  async function run() {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    try {
      await markInquiryAnswered(conversationId, inquiry.inquiry_id);
      setNotice({ kind: "success", text: T.markDone(inquiry.topic) });
      onDone();
    } catch (e) {
      setNotice({ kind: "error", text: T.markError(e.message) });
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  return (
    <>
      {inquiry.status === "waiting" && (
        <>
          {" "}
          <button
            type="button"
            className="btn btn--small"
            onClick={run}
            disabled={!replied || busy}
            title={replied ? T.markHelp : undefined}
          >
            {busy ? T.marking : T.markAnswered}
          </button>
          {!replied && <span className="muted small"> {T.markNeedsReply}</span>}
        </>
      )}
      {notice && <Notice kind={notice.kind} onDismiss={() => setNotice(null)}>{notice.text}</Notice>}
    </>
  );
}
