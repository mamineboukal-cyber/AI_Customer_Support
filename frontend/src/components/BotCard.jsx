import STRINGS from "../strings";
import BotIcon from "./BotIcon";

// Small card that introduces the bot. Its name is the bot_name setting.
export default function BotCard({ botName = STRINGS.botName }) {
  return (
    <section className="card card-bot">
      <BotIcon size={72} />
      <h2>{botName}</h2>
      <p>{STRINGS.botTagline}</p>
    </section>
  );
}
