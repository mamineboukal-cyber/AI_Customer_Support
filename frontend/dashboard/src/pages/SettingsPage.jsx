import { Fragment, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useBlocker } from "react-router";
import STRINGS from "../strings";
import { getSettings, updateSettings } from "../api";
import Timestamp from "../components/Timestamp";
import { formatDate } from "../format";
import { SETTING_FIELDS, serverLength } from "../settingsFields";
import useRequest from "../useRequest";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import Notice from "../components/Notice";
import ConfirmDialog from "../components/ConfirmDialog";
import ChatPreview from "../components/ChatPreview";

const T = STRINGS.settings;
const GROUP_ORDER = ["ui", "store"];

function asValues(list) {
  return Object.fromEntries(list.map((s) => [s.key, s.value]));
}

function label(key) {
  return T.labels[key] ?? key;
}

// The counter warns from 90% of the maximum, and says so in words, not only in colour.
const NEAR = 0.9;

// The most recent change among the settings of one card, or null.
function lastChange(items) {
  const times = items.map((s) => s.updated_at).filter(Boolean);
  if (times.length === 0) return null;
  return times.reduce((a, b) => (new Date(b) > new Date(a) ? b : a));
}

// A long text box starts at its rows and grows with what is typed.
function useAutoGrow(ref, value) {
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || el.tagName !== "TEXTAREA") return;
    el.style.height = "auto";
    if (el.scrollHeight > 0) el.style.height = `${el.scrollHeight + el.offsetHeight - el.clientHeight}px`;
  }, [ref, value]);
}

function reasonText(reason) {
  return T.reasons[reason] ?? T.reasonUnknown;
}

function Field({ setting, value, onChange, disabled, changed, error }) {
  const { key } = setting;
  const field = SETTING_FIELDS[key];
  const id = `setting-${key}`;
  const helpId = `${id}-help`;
  const errorId = `${id}-error`;
  const ref = useRef(null);
  useAutoGrow(ref, value);
  const count = serverLength(value);
  // the limit is the API's; an older server that sends none gets no counter
  const max = Number.isSafeInteger(setting.max_length) ? setting.max_length : null;
  const over = max !== null && count > max;
  const near = max !== null && !over && count >= Math.ceil(max * NEAR);
  const rule = T.rules[setting.rule];
  const Input = field?.multiline ? "textarea" : "input";
  const counterClass = over ? "counter counter--over" : near ? "counter counter--near" : "counter";
  return (
    <div className={changed ? "field field--row field--changed" : "field field--row"}>
      {/* left: what it is and where it is used; right: the input and its counter */}
      <div className="field__meta">
        <div className="field__label-row">
          <label
            htmlFor={id}
            className="field__label"
            title={setting.updated_at ? T.lastChanged(formatDate(setting.updated_at, "full")) : undefined}
          >
            {label(key)}
          </label>
          {changed && (
            <span className="field__changed">
              <span className="dot dot--accent" aria-hidden="true" />
              {T.changedMark}
            </span>
          )}
        </div>
        <p className="field__help" id={helpId}>
          {T.help[key]}
          {rule && <> {rule}.</>}
        </p>
      </div>
      <div className="field__control">
        <Input
          ref={ref}
          id={id}
          dir="auto"
          type={Input === "input" ? "text" : undefined}
          rows={field?.multiline ? (field.rows ?? 2) : undefined}
          value={value}
          onChange={(e) => onChange(key, e.target.value)}
          disabled={disabled}
          aria-describedby={error ? `${helpId} ${errorId}` : helpId}
          aria-invalid={error ? true : undefined}
        />
        {error && (
          <p className="field__error" id={errorId}>
            {reasonText(error)}
          </p>
        )}
        {max !== null && (
          <div className="field__foot">
            <span className={counterClass} aria-live="polite">
              {T.counter(count, max)}
              {over && <> ({T.overLimit})</>}
              {near && <> ({T.nearLimit})</>}
            </span>
          </div>
        )}
      </div>
    </div>
  );
}

export default function SettingsPage() {
  const request = useRequest(getSettings, []);
  const [settings, setSettings] = useState(null); // the list as last read or saved
  const [values, setValues] = useState({}); // what is in the form
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({}); // key -> reason code of the last refused save
  const busy = useRef(false);

  // A fresh read (first load or Retry) replaces the form.
  useEffect(() => {
    if (request.data) {
      setSettings(request.data);
      setValues(asValues(request.data));
    }
  }, [request.data]);

  const changed = useMemo(
    () => (settings ? settings.filter((s) => values[s.key] !== s.value).map((s) => s.key) : []),
    [settings, values],
  );
  const dirty = changed.length > 0;

  // Leaving with unsaved changes: in the app (useBlocker) and closing or reloading the tab.
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) => dirty && currentLocation.pathname !== nextLocation.pathname,
  );
  useEffect(() => {
    if (!dirty) return undefined;
    const warn = (event) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  function onChange(key, value) {
    setValues((v) => ({ ...v, [key]: value }));
    setFieldErrors(({ [key]: _gone, ...rest }) => rest); // edited: its refusal no longer applies
    setNotice(null);
  }

  // Back to the values as last read or saved; nothing is sent.
  function discard() {
    if (busy.current || !settings) return;
    setValues(asValues(settings));
    setFieldErrors({});
    setNotice(null);
  }

  async function save(event) {
    event.preventDefault();
    if (busy.current || !dirty) return;
    busy.current = true;
    setSaving(true);
    setNotice(null);
    setFieldErrors({});
    const keys = changed;
    try {
      // only the changed keys: the API takes {key: new value, ...}
      const saved = await updateSettings(Object.fromEntries(keys.map((k) => [k, values[k]])));
      setSettings(saved);
      setValues(asValues(saved)); // the server's trimmed values
      setNotice({ kind: "success", text: T.saved(keys.map(label)) });
    } catch (e) {
      // the first reason per key; the general notice below keeps the server's whole text
      const byKey = {};
      for (const { key, reason } of e.errors ?? []) byKey[key] ??= reason;
      setFieldErrors(byKey);
      setNotice({ kind: "error", text: e.status === null ? T.saveNetwork(e.message) : T.refused(e.message) });
    } finally {
      busy.current = false;
      setSaving(false);
    }
  }

  const groups = settings
    ? [...GROUP_ORDER, ...new Set(settings.map((s) => s.kind).filter((k) => !GROUP_ORDER.includes(k)))]
        .map((kind) => ({ kind, items: settings.filter((s) => s.kind === kind) }))
        .filter((g) => g.items.length > 0)
    : [];

  return (
    <>
      <PageTitle>{STRINGS.nav.settings}</PageTitle>
      <RequestStatus request={request} loadingText={T.loading} errorText={T.loadError} />
      {settings && settings.length === 0 && <p className="muted">{T.none}</p>}

      {settings && settings.length > 0 && (
        <form onSubmit={save} noValidate>
          <div className="settings-layout">
            {groups.map((g) => {
              const last = lastChange(g.items);
              return (
                <Fragment key={g.kind}>
                  <section className="card settings-card" aria-labelledby={`group-${g.kind}`}>
                    {/* the group, where its texts are used and its latest change; then one row per field */}
                    <div className="settings-card__head">
                      <div>
                        <h2 className="card__title" id={`group-${g.kind}`}>{T.groups[g.kind] ?? g.kind}</h2>
                        {T.groupHelp[g.kind] && <p className="settings-card__help">{T.groupHelp[g.kind]}</p>}
                      </div>
                      {last && <p className="settings-card__date"><Timestamp iso={last} label={T.lastChanged} /></p>}
                    </div>
                    <div className="settings-card__fields">
                      {g.items.map((s) => (
                        <Field key={s.key} setting={s} value={values[s.key] ?? ""} onChange={onChange} disabled={saving} changed={changed.includes(s.key)} error={fieldErrors[s.key]} />
                      ))}
                    </div>
                  </section>
                  {/* next to the chat page texts on wide screens, under them on narrow ones */}
                  {g.kind === "ui" && <ChatPreview values={values} />}
                </Fragment>
              );
            })}
          </div>

          {/* stays at the bottom of the window while the form scrolls; the result of a save shows above the bar */}
          <div className="save-dock">
            {notice && <Notice kind={notice.kind} onDismiss={() => setNotice(null)}>{notice.text}</Notice>}
            <div className="save-bar">
              <span className={dirty ? "save-bar__status save-bar__status--changed" : "save-bar__status"} role="status">
                {dirty && <span className="dot dot--accent" aria-hidden="true" />}
                {dirty ? T.changedCount(changed.length) : T.unchanged}
              </span>
              <div className="save-bar__actions">
                <button type="button" className="btn" onClick={discard} disabled={!dirty || saving}>
                  {T.discard}
                </button>
                <button type="submit" className="btn btn--primary" disabled={!dirty || saving}>
                  {saving ? T.saving : T.save}
                </button>
              </div>
            </div>
          </div>
        </form>
      )}

      {blocker.state === "blocked" && (
        <ConfirmDialog
          title={T.leaveTitle}
          confirmLabel={T.leave}
          cancelLabel={T.stay}
          onConfirm={() => blocker.proceed()}
          onCancel={() => blocker.reset()}
        >
          <p>{T.leaveText(changed.length)}</p>
        </ConfirmDialog>
      )}
    </>
  );
}
