import { useId, useRef, useState } from "react";
import STRINGS from "../strings";
import { editSavedAnswer, removeSavedAnswer } from "../api";
import { serverLength } from "../settingsFields";
import { SAVED_ANSWER_MAX_LENGTH } from "../savedAnswers";
import ConfirmDialog from "./ConfirmDialog";
import Notice from "./Notice";

const S = STRINGS.savedAnswers;

// "n / 600", with "(over the limit)" in words past the maximum. The server decides:
// nothing is blocked here.
export function SavedAnswerCounter({ text }) {
  const n = serverLength(text);
  const over = n > SAVED_ANSWER_MAX_LENGTH;
  return (
    <span className={over ? "counter counter--over" : "counter"} aria-live="polite">
      {S.counter(n, SAVED_ANSWER_MAX_LENGTH)}
      {over && <> ({S.overLimit})</>}
    </span>
  );
}

// One request at a time; the server's own error text stays in the dialog.
function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const running = useRef(false);
  async function run(action, errorText) {
    if (running.current) return;
    running.current = true;
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(errorText(e.message));
    } finally {
      running.current = false;
      setBusy(false);
    }
  }
  return { busy, error, run };
}

// `answer`: {ledger_id, question, answer}. onDone(message) after the server saved it.
export function EditSavedAnswerDialog({ answer, onCancel, onDone }) {
  const [text, setText] = useState(answer.answer);
  const { busy, error, run } = useAction();
  const fieldId = useId();
  const save = () =>
    run(async () => {
      await editSavedAnswer(answer.ledger_id, text);
      onDone(S.edited);
    }, S.editError);
  return (
    <ConfirmDialog
      title={S.editTitle}
      confirmLabel={busy ? S.editing : S.confirmEdit}
      cancelLabel={STRINGS.common.cancel}
      confirmTone="primary"
      busy={busy}
      confirmDisabled={!text.trim()}
      onConfirm={save}
      onCancel={onCancel}
    >
      <p className="muted">{S.editQuestion(answer.question)}</p>
      <div className="field">
        <label htmlFor={fieldId} className="field__label">{S.editField}</label>
        <textarea dir="auto" id={fieldId} rows={5} value={text} onChange={(e) => setText(e.target.value)} disabled={busy} />
        <div className="field__foot"><SavedAnswerCounter text={text} /></div>
      </div>
      <p>{S.editText}</p>
      {error && <Notice kind="error">{error}</Notice>}
    </ConfirmDialog>
  );
}

export function RemoveSavedAnswerDialog({ answer, onCancel, onDone }) {
  const { busy, error, run } = useAction();
  const remove = () =>
    run(async () => {
      await removeSavedAnswer(answer.ledger_id);
      onDone(S.removed);
    }, S.removeError);
  return (
    <ConfirmDialog
      title={S.removeTitle}
      confirmLabel={busy ? S.removing : S.confirmRemove}
      cancelLabel={STRINGS.common.cancel}
      busy={busy}
      onConfirm={remove}
      onCancel={onCancel}
    >
      <p>{S.removeText(answer.question)}</p>
      <blockquote className="topic pre" dir="auto">{answer.answer}</blockquote>
      {error && <Notice kind="error">{error}</Notice>}
    </ConfirmDialog>
  );
}

// The Edit and Remove buttons for one saved answer, with their dialogs.
// onChanged(message) after a successful edit or remove (the caller reloads).
export function SavedAnswerActions({ answer, onChanged, disabled = false, labelled = false }) {
  const [mode, setMode] = useState(null); // null | "edit" | "remove"
  const done = (message) => {
    setMode(null);
    onChanged(message);
  };
  return (
    <>
      <span className="saved-actions">
        <button
          type="button"
          className="btn btn--small"
          disabled={disabled}
          onClick={() => setMode("edit")}
          aria-label={labelled ? S.editLabel(answer.question) : undefined}
        >
          {S.edit}
        </button>
        <button
          type="button"
          className="btn btn--small"
          disabled={disabled}
          onClick={() => setMode("remove")}
          aria-label={labelled ? S.removeLabel(answer.question) : undefined}
        >
          {S.remove}
        </button>
      </span>
      {mode === "edit" && <EditSavedAnswerDialog answer={answer} onCancel={() => setMode(null)} onDone={done} />}
      {mode === "remove" && <RemoveSavedAnswerDialog answer={answer} onCancel={() => setMode(null)} onDone={done} />}
    </>
  );
}
