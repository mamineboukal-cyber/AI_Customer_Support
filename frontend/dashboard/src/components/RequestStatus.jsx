import STRINGS from "../strings";
import Notice from "./Notice";

// The loading line (only while nothing is on screen yet) and the error with Retry.
// `errorText` turns the error message (the server's own text) into the full sentence.
export default function RequestStatus({ request, loadingText, errorText }) {
  const { data, loading, error, reload } = request;
  return (
    <>
      {loading && data === null && <p className="muted" role="status">{loadingText}</p>}
      {error && (
        <Notice kind="error">
          {errorText(error)}{" "}
          <button type="button" className="btn btn--small" onClick={reload}>
            {STRINGS.common.retry}
          </button>
        </Notice>
      )}
    </>
  );
}
