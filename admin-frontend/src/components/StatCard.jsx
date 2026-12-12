import { Link } from "react-router";
import { formatNumber } from "../format";
import Icon from "./Icon";

// One number with its label: the dashboard's number cards. `display` replaces the
// formatted number (a percentage, for instance). `icon` and `tone` (blue,
// violet, amber, rose, teal) add a coloured icon; `to` makes the whole card a link; the number itself stays in text colour.
// `hintTone` ("good" or "bad") colours the hint, for a trend.
export default function StatCard({ label, value, display, hint, hintTone, icon, tone, to }) {
  const className = `stat${tone ? ` stat--${tone}` : ""}${to ? " stat--link" : ""}`;
  const body = (
    <>
      {icon && (
        <span className="stat__icon">
          <Icon name={icon} size={20} />
        </span>
      )}
      <span className="stat__value">{display ?? formatNumber(value)}</span>
      <span className="stat__label">{label}</span>
      {hint && <span className={`stat__hint${hintTone ? ` stat__hint--${hintTone}` : ""}`}>{hint}</span>}
    </>
  );
  return to ? <Link className={className} to={to}>{body}</Link> : <div className={className}>{body}</div>;
}
