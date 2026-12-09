import { useId, useState } from "react";
import STRINGS from "../strings";
import { formatDay, formatWeekday } from "../format";

const T = STRINGS.reports;

// One series, one bar per day: plain SVG, no chart library. Thin bars with a rounded
// top on a shared baseline, the peak labelled, the value of any bar on hover or focus,
// and the same numbers in a table for screen readers.
const W = 560;
const H = 180;
const TOP = 22; // room for the value label
const BOTTOM = 26; // room for the day names
const PLOT = H - TOP - BOTTOM;
// The bar colour is the --c-chart-bar token in styles.css (checked: contrast >= 3:1 on the white card).
const RADIUS = 4;

function barPath(x, width, height) {
  const r = Math.min(RADIUS, height, width / 2);
  const y = TOP + PLOT - height;
  const base = TOP + PLOT;
  return `M${x},${base} V${y + r} Q${x},${y} ${x + r},${y} H${x + width - r} Q${x + width},${y} ${x + width},${y + r} V${base} Z`;
}

export default function DailyBarChart({ days }) {
  const titleId = useId();
  const [active, setActive] = useState(null);
  const values = days.map((d) => (Number.isFinite(d.inquiries) ? d.inquiries : 0));
  const max = Math.max(1, ...values);
  const peak = values.indexOf(Math.max(...values));
  const total = values.reduce((a, b) => a + b, 0);
  const slot = W / Math.max(days.length, 1);
  const barWidth = Math.min(36, slot * 0.45);

  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={titleId} className="chart__svg">
        <title id={titleId}>{T.chartLabel(total)}</title>
        <line x1="0" x2={W} y1={TOP + PLOT} y2={TOP + PLOT} className="chart__baseline" />
        {days.map((d, i) => {
          const value = values[i];
          const height = (value / max) * PLOT;
          const cx = slot * i + slot / 2;
          const showValue = i === active || (active === null && i === peak && value > 0);
          return (
            <g
              key={d.date}
              tabIndex={0}
              onMouseEnter={() => setActive(i)}
              onMouseLeave={() => setActive(null)}
              onFocus={() => setActive(i)}
              onBlur={() => setActive(null)}
              aria-label={T.chartTip(formatDay(d.date), value)}
              data-testid="chart-day"
            >
              {/* hit target: the whole column, wider than the bar */}
              <rect x={slot * i} y={0} width={slot} height={H} fill="transparent" />
              {value > 0 && (
                <path
                  d={barPath(cx - barWidth / 2, barWidth, height)}
                  className="chart__bar"
                  opacity={active === null || active === i ? 1 : 0.45}
                />
              )}
              {showValue && (
                <text x={cx} y={TOP + PLOT - height - 6} textAnchor="middle" className="chart__value">
                  {value}
                </text>
              )}
              <text x={cx} y={H - 8} textAnchor="middle" className="chart__day">
                {formatWeekday(d.date)}
              </text>
              <title>{T.chartTip(formatDay(d.date), value)}</title>
            </g>
          );
        })}
      </svg>
      <table className="visually-hidden">
        <caption>{T.chartTitle}</caption>
        <thead>
          <tr>
            <th scope="col">{T.chartDay}</th>
            <th scope="col">{T.chartValue}</th>
          </tr>
        </thead>
        <tbody>
          {days.map((d, i) => (
            <tr key={d.date}>
              <td>{formatDay(d.date)}</td>
              <td>{values[i]}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
