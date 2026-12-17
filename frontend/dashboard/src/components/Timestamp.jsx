import { formatDate } from "../format";

export default function Timestamp({ iso, label }) {
  const text = formatDate(iso);
  const content = label ? label(text) : text;
  if (text === "—") return content;
  return <time dateTime={iso} title={formatDate(iso, "full")}>{content}</time>;
}
