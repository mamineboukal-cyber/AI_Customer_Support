import { useEffect, useId } from "react";

// A modal confirmation. Escape and the backdrop cancel, except while `busy`.
// Focus starts on Cancel, so pressing Enter by reflex does not delete anything.
// `confirmTone`: "danger" (default, red) or "primary". `confirmDisabled` disables only
// the confirm button (for example while a text in the dialog is empty).
export default function ConfirmDialog({ title, children, confirmLabel, cancelLabel, busy, onConfirm, onCancel, confirmTone = "danger", confirmDisabled = false }) {
  const titleId = useId();
  const bodyId = useId();

  useEffect(() => {
    function onKey(event) {
      if (event.key === "Escape" && !busy) onCancel();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [busy, onCancel]);

  return (
    <div className="backdrop" onMouseDown={(e) => e.target === e.currentTarget && !busy && onCancel()}>
      <div className="dialog" role="alertdialog" aria-modal="true" aria-labelledby={titleId} aria-describedby={bodyId}>
        <h2 id={titleId}>{title}</h2>
        <div id={bodyId}>{children}</div>
        <div className="dialog__actions">
          <button type="button" className="btn" onClick={onCancel} disabled={busy} autoFocus>
            {cancelLabel}
          </button>
          <button type="button" className={`btn btn--${confirmTone}`} onClick={onConfirm} disabled={busy || confirmDisabled}>
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
