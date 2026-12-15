import { useRef, useState } from "react";
import STRINGS from "../strings";
import { returnToBot } from "../api";
import ConfirmDialog from "./ConfirmDialog";
import Notice from "./Notice";

const T = STRINGS.conversations;

// "Return to bot" behind a short confirmation, then a notice saying what changed.
// The button shows only while `showButton`; the result notice outlives it.
export default function ReturnToBot({ conversationId, showButton, onDone }) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState(null); // {kind, text}
  const lock = useRef(false);

  async function run() {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    try {
      const r = await returnToBot(conversationId);
      setNotice({ kind: "success", text: T.returnDone(r.changed, r.previous_mode) });
      onDone();
    } catch (e) {
      setNotice({ kind: "error", text: T.returnError(e.message) });
    } finally {
      lock.current = false;
      setBusy(false);
      setConfirming(false);
    }
  }

  return (
    <>
      {showButton && (
        <button type="button" className="btn" onClick={() => { setNotice(null); setConfirming(true); }}>
          {T.returnToBot}
        </button>
      )}
      {notice && <Notice kind={notice.kind} onDismiss={() => setNotice(null)}>{notice.text}</Notice>}
      {confirming && (
        <ConfirmDialog
          title={T.returnTitle}
          confirmLabel={busy ? T.returning : T.returnToBot}
          cancelLabel={STRINGS.common.cancel}
          confirmTone="primary"
          busy={busy}
          onConfirm={run}
          onCancel={() => setConfirming(false)}
        >
          <p>{T.returnBody}</p>
        </ConfirmDialog>
      )}
    </>
  );
}
