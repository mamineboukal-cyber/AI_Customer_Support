import STRINGS from "./strings";
import useChat from "./useChat";
import useSettings from "./useSettings";
import ChatCard from "./components/ChatCard";
import BotCard from "./components/BotCard";
import QuickQuestions from "./components/QuickQuestions";
import StoreFacts from "./components/StoreFacts";
import "./styles/tokens.css";
import "./styles/app.css";

// The page: four bento cards. The chat comes first in the HTML, so on a phone
// (one column) it is the first thing you see.
export default function App() {
  const chat = useChat();
  // the admin's texts when they arrive; the page's own texts until then
  const texts = useSettings();

  return (
    <div className="page" dir={STRINGS.dir} lang={STRINGS.locale}>
      <main className="bento">
        <ChatCard
          messages={chat.messages}
          waiting={chat.waiting}
          mode={chat.mode}
          onSend={chat.send}
          onRetry={chat.retry}
          onRate={chat.rate}
          onNewChat={chat.newChat}
          texts={texts}
        />
        <BotCard botName={texts.botName} />
        <QuickQuestions disabled={chat.waiting} onAsk={chat.send} />
        <StoreFacts />
      </main>
    </div>
  );
}
