import { Link } from "react-router";
import { formatNumber } from "../format";

// Linked metrics lead to the corresponding filtered queue.
export default function StatCard({ label, value, display, hint, hintTone, to }) {
  const className = to ? "stat stat--link" : "stat";
  const body = (
    <>
      <span className="stat__label">{label}</span>
      <span className="stat__value">{display ?? formatNumber(value)}</span>
      {hint && <span className={`stat__hint${hintTone ? ` stat__hint--${hintTone}` : ""}`}>{hint}</span>}
    </>
  );
  return to ? <Link className={className} to={to}>{body}</Link> : <div className={className}>{body}</div>;
}
