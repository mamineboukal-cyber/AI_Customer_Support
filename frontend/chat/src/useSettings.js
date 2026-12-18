import { useEffect, useState } from "react";
import STRINGS from "./strings";
import { fetchSettings } from "./api";

// The page's own texts: shown at once, and kept when GET /settings fails or is slow.
export const FALLBACK_TEXTS = {
  botName: STRINGS.botName,
  welcome: STRINGS.greeting,
  handoffNotice: STRINGS.handoffNotice,
  errorText: STRINGS.errorText,
  waitingNotice: STRINGS.waitingNotice,
};

// The texts the admin can edit (bot name, welcome message, error text). The page
// never waits for them: it starts with FALLBACK_TEXTS and swaps in the server's
// texts when (and if) they arrive.
export default function useSettings() {
  const [texts, setTexts] = useState(FALLBACK_TEXTS);

  useEffect(() => {
    let live = true;
    fetchSettings()
      .then((fromServer) => {
        if (live) setTexts((current) => ({ ...current, ...fromServer, loaded: true }));
      })
      .catch(() => {
        // keep the fallback texts
      });
    return () => {
      live = false;
    };
  }, []);

  return texts;
}
