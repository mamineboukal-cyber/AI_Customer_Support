import STRINGS from "../strings";
import Badge from "./Badge";

const TONES = { pending: "warning", reviewed: "accent", resolved: "success", ignored: "neutral" };

// The status of a ledger question; an unknown value is shown as the API sent it.
export default function QuestionStatus({ status }) {
  const T = STRINGS.inquiries;
  return (
    <Badge tone={TONES[status] ?? "neutral"} title={T.statusHelp[status]}>
      {T.status[status] ?? status}
    </Badge>
  );
}
