import STRINGS from "../strings";
import { formatNumber, formatPercent } from "../format";
import StatCard from "./StatCard";

const T = STRINGS.reports;

// A satisfaction rate from the API is 0 to 1; null when nobody rated.
export function formatRate(rate) {
  return Number.isFinite(rate) ? formatPercent(rate * 100) : T.noRatings;
}

function value(metric, n) {
  return metric === "satisfaction" ? formatRate(n) : formatNumber(n);
}

function changeText(row) {
  if (!row.trend) return T.noComparison;
  if (row.trend === "same") return T.change.same;
  const size = Math.abs(row.change);
  const amount = row.metric === "satisfaction" ? T.points(Math.round(size * 100)) : formatNumber(size);
  return T.change[row.trend](amount);
}

// The report's comparison rows (app.reports.compare) as number cards: this week's value,
// the change in green when it is good news and red when it is not, and last week's.
export default function WeekComparison({ rows }) {
  return (
    <div className="stats">
      {rows.map((row) => (
        <StatCard
          key={row.metric}
          label={T.metrics[row.metric] ?? row.metric}
          display={value(row.metric, row.this_week)}
          hint={`${changeText(row)}. ${T.previous(value(row.metric, row.previous_week))}`}
          hintTone={row.better === true ? "good" : row.better === false ? "bad" : undefined}
        />
      ))}
    </div>
  );
}
