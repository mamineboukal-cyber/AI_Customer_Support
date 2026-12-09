import { useRef, useState } from "react";
import STRINGS from "../strings";
import { requeueInquiry, setInquiryStatus } from "../api";
import ConfirmDialog from "./ConfirmDialog";
import Notice from "./Notice";

const T = STRINGS.inquiries;

// Each action appears only where the API allows it (app.rag.admin_answers):
// - ignore: from pending or reviewed (TRANSITIONS["ignored"])
// - back to pending: from ignored (TRANSITIONS["pending"])
// - requeue: when an inquiry is "answered" (answered but not delivered)
export default function StatusActions({ question: q, onDone }) {
  const [running, setRunning] = useState(false);
  const [confirmIgnore, setConfirmIgnore] = useState(false);
  const [notice, setNotice] = useState(null);
  const busy = useRef(false);

  const canIgnore = q.status === "pending" || q.status === "reviewed";
  const canRestore = q.status === "ignored";
  const undelivered = q.inquiries.filter((i) => i.status === "answered").length;

  async function run(action) {
    if (busy.current) return;
    busy.current = true;
    setRunning(true);
    setNotice(null);
    try {
      setNotice({ kind: "success", text: await action() });
    } catch (e) {
      setNotice({ kind: "error", text: T.actionError(e.message) });
    } finally {
      busy.current = false;
      setRunning(false);
      setConfirmIgnore(false);
      onDone();
    }
  }

  const ignore = () => run(async () => (await setInquiryStatus(q.id, "ignored"), T.ignored));
  const restore = () => run(async () => (await setInquiryStatus(q.id, "pending"), T.restored));
  const requeue = () => run(async () => T.requeued((await requeueInquiry(q.id)).requeued.length));

  return (
    <section className="card" aria-labelledby="actions-title">
      <h2 className="card__title" id="actions-title">{T.actionsTitle}</h2>
      {!canIgnore && !canRestore && undelivered === 0 && <p className="muted">{T.noActions}</p>}
      <div className="action-list">
        {canIgnore && (
          <div>
            <button type="button" className="btn" disabled={running} onClick={() => setConfirmIgnore(true)}>
              {T.ignore}
            </button>
            <p className="muted small">{T.ignoreHelp}</p>
          </div>
        )}
        {canRestore && (
          <div>
            <button type="button" className="btn" disabled={running} onClick={restore}>
              {T.restore}
            </button>
            <p className="muted small">{T.restoreHelp}</p>
          </div>
        )}
        {undelivered > 0 && (
          <div>
            <button type="button" className="btn" disabled={running} onClick={requeue}>
              {T.requeue(undelivered)}
            </button>
            <p className="muted small">{T.requeueHelp}</p>
          </div>
        )}
      </div>
      {running && !confirmIgnore && <p className="muted" role="status">{T.working}</p>}
      {notice && <Notice kind={notice.kind} onDismiss={() => setNotice(null)}>{notice.text}</Notice>}

      {confirmIgnore && (
        <ConfirmDialog
          title={T.confirmIgnoreTitle}
          confirmLabel={running ? T.working : T.confirmIgnore}
          cancelLabel={STRINGS.common.cancel}
          busy={running}
          onConfirm={ignore}
          onCancel={() => setConfirmIgnore(false)}
        >
          <p>{T.confirmIgnoreText}</p>
          <p className="muted">{T.confirmIgnoreWaiting(q.waiting)}</p>
        </ConfirmDialog>
      )}
    </section>
  );
}
