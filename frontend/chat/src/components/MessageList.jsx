import { useEffect, useRef, useState } from "react";
import Welcome, { Topics } from "./Welcome";
import Message from "./Message";
import ErrorNotice from "./ErrorNotice";
import TypingIndicator from "./TypingIndicator";
import { FALLBACK_TEXTS } from "../useSettings";
import STRINGS from "../strings";

export default function MessageList({ messages, waiting, onRetry, onRate, onSend, mode, texts = FALLBACK_TEXTS }) {
  const scroll = useRef(null);
  const pinned = useRef(true);
  const [restored] = useState(() => new Set(messages.map(message => message.id)));
  const last = messages.at(-1);
  const welcome = onSend && last?.greeting && messages.length === 1;
  // Keep the intro only for its exit animation. The request starts immediately.
  const [wasWelcome, setWasWelcome] = useState(welcome);
  const leaving = wasWelcome && !welcome &&
    window.matchMedia?.("(prefers-reduced-motion: no-preference)").matches;
  useEffect(() => {
    if (!leaving) {
      setWasWelcome(welcome);
      return;
    }
    const timer = setTimeout(() => setWasWelcome(false), 300);
    return () => clearTimeout(timer);
  }, [welcome, leaving]);

  const asked = new Set(messages.filter(m => m.role === "user").map(m => m.text));
  const suggestions = STRINGS.topics.filter(t => !asked.has(t.question)).slice(-2);
  const suggest = onSend && mode === "bot" && !waiting && last?.role === "bot" &&
    !last.greeting && !last.byAdmin && (!last.kind || last.kind === "normal");

  useEffect(() => {
    const node = scroll.current;
    if (last?.role === "user" || welcome) pinned.current = true;
    if (pinned.current) node.scrollTop = welcome ? 0 : node.scrollHeight;
  }, [last?.id, last?.role, welcome, waiting]);

  function rememberPosition({ currentTarget: node }) {
    pinned.current = node.scrollHeight - node.scrollTop - node.clientHeight < 48;
  }

  return (
    <div className="message-scroll" ref={scroll} onScroll={rememberPosition}>
      {(welcome || leaving) && (
        <div className={welcome ? "intro" : "intro collapsing"} inert={!welcome}>
          <Welcome welcome={texts.welcome} onSend={onSend} />
        </div>
      )}
      <ol className="message-list" role="log" aria-live="polite">
        {messages.map((message) => {
          // the old "no live agent" card is no longer drawn
          if ((onSend && message.greeting) || message.role === "handoff") return null;
          if (message.role === "error")
            return (
              <ErrorNotice
                key={message.id}
                text={message.tooFast ? STRINGS.tooFastText : texts.errorText}
                onRetry={() => onRetry(message.id)}
              />
            );
          return (
            <Message key={message.id} restored={restored.has(message.id)} message={message} botName={texts.botName} welcome={texts.welcome} onRate={onRate} />
          );
        })}
      </ol>
      {waiting && <TypingIndicator />}
      {suggest && suggestions.length > 0 && <Topics topics={suggestions} onSend={onSend} />}
    </div>
  );
}
