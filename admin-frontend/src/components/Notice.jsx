import STRINGS from "../strings";

// A result message: success / info / error. Errors are announced at once (alert),
// the others politely (status).
export default function Notice({ kind, children, onDismiss }) {
  return (
    <div className={`notice notice--${kind}`} role={kind === "error" ? "alert" : "status"}>
      <span>{children}</span>
      {onDismiss && (
        <button type="button" className="btn--link" onClick={onDismiss}>
          {STRINGS.documents.dismiss}
        </button>
      )}
    </div>
  );
}
