import STRINGS from "../strings";

// Shown when the server could not be reached. Never shows technical details.
// `text` is the error_message setting (the same text as the server's own error replies).
export default function ErrorNotice({ text = STRINGS.errorText, onRetry }) {
  return (
    <li className="error-notice" role="alert">
      <p>{text}</p>
      <button type="button" className="retry-button" onClick={onRetry}>
        {STRINGS.retry}
      </button>
    </li>
  );
}
