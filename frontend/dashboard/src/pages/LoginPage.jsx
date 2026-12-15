import { useId, useState } from "react";
import STRINGS from "../strings";
import { login } from "../api";

const T = STRINGS.login;

// The sign-in form, shown by AuthGate while there is no token. onSignedIn is called
// once the server accepted the name and password (the token is already stored).
export default function LoginPage({ onSignedIn, notice = null }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [sending, setSending] = useState(false);
  const nameId = useId();
  const passwordId = useId();

  async function submit(event) {
    event.preventDefault();
    setSending(true);
    setError(null);
    try {
      await login(username, password);
      onSignedIn();
    } catch (e) {
      setError(e.message);
      setSending(false);
    }
  }

  return (
    <main className="login" dir={STRINGS.dir} lang={STRINGS.locale}>
      <form className="card login__card" onSubmit={submit}>
        <h1 className="login__title"><img src="/brand/polychat-logo.svg" width="180" alt={STRINGS.appName} /> {STRINGS.appSubtitle}</h1>
        <p className="muted">{T.intro}</p>
        {notice && !error && <p className="notice notice--info">{notice}</p>}
        {error && <p className="notice notice--error" role="alert">{error}</p>}
        <div className="field">
          <label htmlFor={nameId} className="field__label">{T.username}</label>
          <input id={nameId} autoComplete="username" required value={username}
            onChange={(e) => setUsername(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor={passwordId} className="field__label">{T.password}</label>
          <input id={passwordId} type="password" autoComplete="current-password" required
            value={password} onChange={(e) => setPassword(e.target.value)} />
        </div>
        <button type="submit" className="btn btn--primary" disabled={sending}>
          {sending ? T.submitting : T.submit}
        </button>
      </form>
    </main>
  );
}
