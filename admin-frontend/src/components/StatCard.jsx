import { formatNumber } from "../format";
import Icon from "./Icon";

// One number with its label: the dashboard's number cards. `icon` and `tone` (blue,
// violet, amber, rose, teal) add a coloured icon; the number itself stays in text colour.
export default function StatCard({ label, value, hint, icon, tone }) {
  return (
    <div className={`stat${tone ? ` stat--${tone}` : ""}`}>
      {icon && (
        <span className="stat__icon">
          <Icon name={icon} size={20} />
        </span>
      )}
      <span className="stat__value">{formatNumber(value)}</span>
      <span className="stat__label">{label}</span>
      {hint && <span className="stat__hint">{hint}</span>}
    </div>
  );
}
