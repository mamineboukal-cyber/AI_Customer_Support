import STRINGS from "../strings";
import Badge from "./Badge";

const TONES = { waiting_human: "warning", human: "accent", bot: "neutral" };

// The handoff mode of a conversation. No badge for a missing or unknown mode
// (an older server does not send it).
export default function ModeBadge({ mode }) {
  if (!Object.hasOwn(TONES, mode)) return null;
  return <Badge tone={TONES[mode]}>{STRINGS.conversations.modeBadges[mode]}</Badge>;
}
