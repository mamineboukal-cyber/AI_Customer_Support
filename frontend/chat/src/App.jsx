import { useEffect, useRef } from "react";
import STRINGS from "./strings";
import useChat from "./useChat";
import useSettings from "./useSettings";
import { isEmbedded, notifyParent } from "./embed";
import ChatCard from "./components/ChatCard";
import BotCard from "./components/BotCard";
import QuickQuestions from "./components/QuickQuestions";
import StoreFacts from "./components/StoreFacts";
import "./styles/app.css";

// The page: four workspace cards. The chat comes first in the HTML, so on a phone
// (one column) it is the first thing you see.
// With ?embed=1 (inside the widget's iframe) only the chat card is shown, filling the
// frame, with a close button; see embed.js.
export default function App() {
  const chat = useChat();
  // the admin's texts when they arrive; the page's own texts until then
  const texts = useSettings();
  const embedded = useRef(isEmbedded()).current;

  useEmbedEvents(embedded, chat.messages);

  const card = (
    <ChatCard
      messages={chat.messages}
      waiting={chat.waiting}
      mode={chat.mode}
      onSend={chat.send}
      onRetry={chat.retry}
      onRate={chat.rate}
      onNewChat={chat.newChat}
      onClose={embedded ? () => notifyParent("close") : undefined}
      texts={texts}
    />
  );

  if (embedded) {
    return (
      <div className="page page-embed" dir={STRINGS.dir} lang={STRINGS.locale}>
        {card}
      </div>
    );
  }

  return (
    <div className="page" dir={STRINGS.dir} lang={STRINGS.locale}>
      <main className="workspace">
        {card}
        <BotCard botName={texts.botName} />
        <QuickQuestions disabled={chat.waiting} onAsk={chat.send} />
        <StoreFacts />
      </main>
    </div>
  );
}

// Embed mode only: a transparent page, Esc asks the widget to close (the key never
// reaches the store page while focus is in the iframe), and every new bot reply is
// announced so the widget can show its unread dot. Replies restored from storage
// on load are not new.
function useEmbedEvents(embedded, messages) {
  const seen = useRef(messages.length);

  useEffect(() => {
    if (!embedded) return undefined;
    document.documentElement.classList.add("embed");
    function onKeyDown(event) {
      if (event.key === "Escape") notifyParent("close");
    }
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.documentElement.classList.remove("embed");
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [embedded]);

  useEffect(() => {
    const fresh = messages.slice(seen.current);
    seen.current = messages.length;
    if (embedded && fresh.some((m) => m.role === "bot" && !m.greeting)) notifyParent("message");
  }, [embedded, messages]);
}
