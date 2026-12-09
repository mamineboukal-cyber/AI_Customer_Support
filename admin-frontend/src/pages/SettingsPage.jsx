import { useEffect, useMemo, useRef, useState } from "react";
import { useBlocker } from "react-router";
import STRINGS from "../strings";
import { getSettings, updateSettings } from "../api";
import { formatDate } from "../format";
import { SETTING_FIELDS, serverLength } from "../settingsFields";
import useRequest from "../useRequest";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import Notice from "../components/Notice";
import ConfirmDialog from "../components/ConfirmDialog";

const T = STRINGS.settings;
const GROUP_ORDER = ["ui", "store"];

function asValues(list) {
  return Object.fromEntries(list.map((s) => [s.key, s.value]));
}

function label(key) {
  return T.labels[key] ?? key;
}

function Field({ setting, value, onChange, disabled }) {
  const { key } = setting;
  const field = SETTING_FIELDS[key];
  const id = `setting-${key}`;
  const helpId = `${id}-help`;
  const count = serverLength(value);
  const over = field && count > field.maxLength;
  const Input = field?.multiline ? "textarea" : "input";
  return (
    <div className={field?.multiline ? "field field--wide" : "field"}>
      <label htmlFor={id} className="field__label">{label(key)}</label>
      <p className="muted small" id={helpId}>
        {T.help[key]}
        {key === "support_email" && <> {T.emailRule}</>}
      </p>
      <Input
        id={id}
        type={Input === "input" ? "text" : undefined}
        rows={field?.multiline ? 3 : undefined}
        value={value}
        onChange={(e) => onChange(key, e.target.value)}
        disabled={disabled}
        aria-describedby={helpId}
      />
      <div className="field__foot small">
        {field && (
          <span className={over ? "counter counter--over" : "counter"} aria-live="polite">
            {T.counter(count, field.maxLength)}
            {over && <> ({T.overLimit})</>}
          </span>
        )}
        {setting.updated_at && <span className="muted">{T.lastChanged(formatDate(setting.updated_at))}</span>}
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
    setNotice(null);
  }

  async function save(event) {
    event.preventDefault();
    if (busy.current || !dirty) return;
    busy.current = true;
    setSaving(true);
    setNotice(null);
    const keys = changed;
    try {
      // only the changed keys: the API takes {key: new value, ...}
      const saved = await updateSettings(Object.fromEntries(keys.map((k) => [k, values[k]])));
      setSettings(saved);
      setValues(asValues(saved)); // the server's trimmed values
      setNotice({ kind: "success", text: T.saved(keys.map(label)) });
    } catch (e) {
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
      <p className="page__intro">{T.intro}</p>
      <RequestStatus request={request} loadingText={T.loading} errorText={T.loadError} />
      {settings && settings.length === 0 && <p className="muted">{T.none}</p>}

      {settings && settings.length > 0 && (
        <form onSubmit={save} noValidate>
          <div className="settings-groups">
          {groups.map((g) => (
            <section key={g.kind} className="card settings-group" aria-labelledby={`group-${g.kind}`}>
              {/* the group and where its texts are used, then its fields */}
              <div className="settings-group__intro">
                <h2 className="card__title" id={`group-${g.kind}`}>{T.groups[g.kind] ?? g.kind}</h2>
                {T.groupHelp[g.kind] && <p className="muted small">{T.groupHelp[g.kind]}</p>}
              </div>
              <div className="settings-group__fields">
                {g.items.map((s) => (
                  <Field key={s.key} setting={s} value={values[s.key] ?? ""} onChange={onChange} disabled={saving} />
                ))}
              </div>
            </section>
          ))}
          </div>

          <div className="save-bar">
            <button type="submit" className="btn btn--primary" disabled={!dirty || saving}>
              {saving ? T.saving : T.save}
            </button>
            <span className="muted" role="status">{dirty ? T.changedCount(changed.length) : T.unchanged}</span>
          </div>
          {notice && <Notice kind={notice.kind} onDismiss={() => setNotice(null)}>{notice.text}</Notice>}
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
