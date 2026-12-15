import Icon from "../../../shared/Icon";
import STRINGS from "../strings";

// Small card that introduces the bot. Its name is the bot_name setting.
export default function BotCard({ botName = STRINGS.botName }) {
  return (
    <section className="card card-bot">
      <span className="assistant-mark"><Icon name="conversations" /></span>
      <h2>{botName}</h2>
      <p>{STRINGS.botTagline}</p>
    </section>
  );
}
