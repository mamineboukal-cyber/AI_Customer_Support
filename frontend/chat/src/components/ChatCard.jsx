import Icon from "../../../shared/Icon";
import STRINGS from "../strings";
import MessageList from "./MessageList";
import ModeBanner from "./ModeBanner";
import Composer from "./Composer";
import { FALLBACK_TEXTS } from "../useSettings";

// The big card: a header (icon, title, "New chat"), the messages, the input.
// onClose (embed mode only) adds a close button to the header.
export default function ChatCard({ messages, waiting, mode = "bot", onSend, onRetry, onRate, onNewChat, onClose, texts = FALLBACK_TEXTS }) {
  return (
    <section className="card card-chat" aria-label={STRINGS.title}>
      <header className="chat-header">
        <div className="chat-header-text">
          <h1><img src="/brand/polychat-logo.svg" alt={STRINGS.title} /></h1>
          <p>{texts.botName}</p>
        </div>
        <button type="button" className="new-chat-button" onClick={onNewChat}>
          <Icon name="plus" /> {STRINGS.newChat}
        </button>
        {onClose && (
          <button type="button" className="close-button" onClick={onClose} aria-label={STRINGS.closeChat}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true" focusable="false">
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          </button>
        )}
      </header>
      <ModeBanner mode={mode} notice={texts.waitingNotice} />
      <MessageList messages={messages} waiting={waiting} onRetry={onRetry} onRate={onRate} texts={texts} />
      <Composer disabled={waiting} onSend={onSend} />
    </section>
  );
}
