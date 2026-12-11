import STRINGS from "../strings";
import BotIcon from "./BotIcon";
import MessageList from "./MessageList";
import ModeBanner from "./ModeBanner";
import Composer from "./Composer";
import { FALLBACK_TEXTS } from "../useSettings";

// The big card: a header (icon, title, "New chat"), the messages, the input.
export default function ChatCard({ messages, waiting, mode = "bot", onSend, onRetry, onRate, onNewChat, texts = FALLBACK_TEXTS }) {
  return (
    <section className="card card-chat" aria-label={STRINGS.title}>
      <header className="chat-header">
        <BotIcon size={40} />
        <div className="chat-header-text">
          <h1>{STRINGS.title}</h1>
          <p>{texts.botName}</p>
        </div>
        <button type="button" className="new-chat-button" onClick={onNewChat}>
          {STRINGS.newChat}
        </button>
      </header>
      <ModeBanner mode={mode} notice={texts.waitingNotice} />
      <MessageList messages={messages} waiting={waiting} onRetry={onRetry} onRate={onRate} texts={texts} />
      <Composer disabled={waiting} onSend={onSend} />
    </section>
  );
}
