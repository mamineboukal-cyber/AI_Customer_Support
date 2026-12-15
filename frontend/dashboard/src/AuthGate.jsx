import { useEffect, useState } from "react";
import STRINGS from "./strings";
import { getToken, SIGNED_OUT } from "./auth";
import LoginPage from "./pages/LoginPage";

// Shows the dashboard (children) once the admin has a token, the sign-in page
// otherwise. A 401 from any request (api.js) or the Sign out button signs out.
export default function AuthGate({ children }) {
  const [signedIn, setSignedIn] = useState(() => Boolean(getToken()));
  const [ended, setEnded] = useState(false);

  useEffect(() => {
    function onSignedOut() {
      setEnded(true);
      setSignedIn(false);
    }
    window.addEventListener(SIGNED_OUT, onSignedOut);
    return () => window.removeEventListener(SIGNED_OUT, onSignedOut);
  }, []);

  if (signedIn) return children;
  return (
    <LoginPage
      notice={ended ? STRINGS.login.expired : null}
      onSignedIn={() => {
        setEnded(false);
        setSignedIn(true);
      }}
    />
  );
}
