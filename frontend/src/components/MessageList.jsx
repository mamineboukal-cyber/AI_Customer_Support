import { useEffect, useRef } from "react";
import Message from "./Message";
import ErrorNotice from "./ErrorNotice";
import TypingIndicator from "./TypingIndicator";
import { FALLBACK_TEXTS } from "../useSettings";
import STRINGS from "../strings";

// The scrolling list of everything in the chat. Each item's `role` decides
// how it is drawn. It scrolls to the newest item whenever something changes.
// `texts`: the editable texts (bot name, welcome message, error text).
export default function MessageList({ messages, waiting, onRetry, onRate, texts = FALLBACK_TEXTS }) {
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [messages, waiting]);

  return (
    <div className="message-scroll">
      <ol className="message-list" role="log" aria-live="polite">
        {messages.map((message) => {
          // the old "no live agent" card is no longer drawn
          if (message.role === "handoff") return null;
          if (message.role === "error")
            return (
              <ErrorNotice
                key={message.id}
                text={message.tooFast ? STRINGS.tooFastText : texts.errorText}
                onRetry={() => onRetry(message.id)}
              />
            );
          return (
            <Message key={message.id} message={message} botName={texts.botName} welcome={texts.welcome} onRate={onRate} />
          );
        })}
      </ol>
      {waiting && <TypingIndicator />}
      <div ref={endRef} />
    </div>
  );
}
