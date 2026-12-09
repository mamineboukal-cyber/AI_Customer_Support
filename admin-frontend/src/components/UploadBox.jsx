import { useRef, useState } from "react";
import STRINGS from "../strings";
import Icon from "./Icon";

const T = STRINGS.documents;

// File picker and drop zone for one PDF. The file is not checked here: the server
// decides (type, size, content) and its own error text is shown.
export default function UploadBox({ uploading, onFile, onTooMany }) {
  const input = useRef(null);
  const [over, setOver] = useState(false);
  const busy = uploading !== null;

  function onDrop(event) {
    event.preventDefault();
    setOver(false);
    if (busy) return;
    const files = event.dataTransfer?.files ?? [];
    if (files.length > 1) onTooMany();
    else if (files.length === 1) onFile(files[0]);
  }

  function onChange(event) {
    const file = event.target.files?.[0];
    event.target.value = ""; // so the same file can be chosen again
    if (file) onFile(file);
  }

  return (
    <section className="card" aria-labelledby="upload-title">
      <div className="card__head">
        <h2 className="card__title" id="upload-title">{T.uploadTitle}</h2>
      </div>
      <div
        className={`dropzone${over ? " dropzone--over" : ""}${busy ? " dropzone--busy" : ""}`}
        data-testid="dropzone"
        onDragOver={(e) => {
          e.preventDefault();
          if (!busy) setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
        aria-busy={busy}
      >
        <Icon name="upload" size={28} />
        {busy ? (
          <p role="status">{T.uploading(uploading)}</p>
        ) : (
          <p>
            {T.dropHere}{" "}
            <button type="button" className="btn--link" onClick={() => input.current?.click()}>
              {T.choose}
            </button>
          </p>
        )}
        <p className="muted">{T.uploadHint}</p>
        <input
          ref={input}
          type="file"
          accept=".pdf,application/pdf"
          className="visually-hidden"
          aria-label={T.choose}
          tabIndex={-1}
          disabled={busy}
          onChange={onChange}
        />
      </div>
    </section>
  );
}
