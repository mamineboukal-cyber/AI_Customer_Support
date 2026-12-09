import { formatNumber } from "../format";

// One number with its label: the dashboard's number cards.
export default function StatCard({ label, value, hint }) {
  return (
    <div className="stat">
      <span className="stat__value">{formatNumber(value)}</span>
      <span className="stat__label">{label}</span>
      {hint && <span className="stat__hint">{hint}</span>}
    </div>
  );
}
