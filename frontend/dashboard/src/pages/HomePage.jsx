import { Link } from "react-router";
import STRINGS from "../strings";
import { getStats, getWaitingCount } from "../api";
import { formatDay, formatNumber, formatPercent } from "../format";
import useRequest from "../useRequest";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import Icon from "../components/Icon";
import NeedsAttention from "../components/NeedsAttention";
import LatestReport from "../components/LatestReport";
import HomeActivity from "./HomeActivity";
import "./HomePage.css";

const T = STRINGS.home;
const METRICS = [
  ["conversations_today", "conversations", "Conversations today"],
  ["messages_today", "message", "Messages"],
  ["handoffs_today", "handoff", "Handoffs"],
  ["inquiries_today", "promise", "Follow-up promises"],
  ["errors_today", "alert", "Errors"],
  ["documents", "documents", "Documents"],
];
const QUICK = [
  ["/documents", "upload", T.quickUpload],
  ["/inquiries", "inquiries", T.quickInquiries],
  ["/settings", "settings", T.quickSettings],
];

// Home-only symbols complement the dashboard's shared line icons.
const PATHS = {
  agent: "M4 13v-2a8 8 0 0 1 16 0v5a4 4 0 0 1-4 4h-3M4 12h3v6H5a2 2 0 0 1-2-2v-2a2 2 0 0 1 1-2ZM20 12h-3v6h2a2 2 0 0 0 2-2v-2a2 2 0 0 0-1-2Z",
  message: "M4 4h16v13H9l-5 4ZM8 9h8M8 13h5",
  promise: "M5 5h14v16H5zM9 3v4m6-4v4M8 14l3 3 5-6",
};
function HomeIcon({ name }) {
  if (!PATHS[name]) return <Icon name={name} />;
  return (
    <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
      <path d={PATHS[name]} />
    </svg>
  );
}

function Queues({ stats, waiting }) {
  const queues = [
    [stats?.waiting_inquiries, "inbox", T.stats.waiting_inquiries, "Answer open questions", "Review inquiries", "/inquiries?show=waiting&sort=waiting"],
    [waiting, "agent", T.waitingTitle, "Reply to customers directly", "Open conversations", "/conversations?mode=waiting_human"],
    [stats?.new_waiting_today, "clock", T.stats.new_waiting_today, "Check today’s requests", "See newest first", "/inquiries?show=waiting&sort=newest"],
  ];
  if (queues.every(([count]) => count === 0)) {
    return <p className="home-clear" role="status"><Icon name="check" />All caught up. No inquiries or customers are waiting.</p>;
  }
  return (
    <div className="stats home-queues">
      {queues.map(([count, icon, label, action, button, to]) => Number.isSafeInteger(count) && (
        <Link key={icon} className="home-queue" to={to} data-waiting={count > 0}>
          <span className="home-queue-label"><HomeIcon name={icon} />{label}</span>
          <strong>{formatNumber(count)}</strong>
          <span className="home-action">{action}</span>
          <span className="home-button">{button}</span>
        </Link>
      ))}
    </div>
  );
}

function Metrics({ stats }) {
  return (
    <section className="home-metrics" aria-label={T.statsLabel}>
      {METRICS.map(([key, icon, label]) => stats[key] !== undefined && (
        <div key={key} tabIndex={0} title={T.statHints[key]} aria-label={T.stats[key]}
          role="group" className={key === "errors_today" && stats[key] > 0 ? "home-errors" : undefined}>
          <span><HomeIcon name={icon} />{label}</span>
          <strong>{formatNumber(stats[key])}</strong>
        </div>
      ))}
    </section>
  );
}

function Satisfaction({ stats }) {
  const { ratings_up: up = 0, ratings_down: down = 0, satisfaction_days: days, satisfaction_rate: rate } = stats;
  return (
    <section className="stat home-rating" aria-labelledby="rating-title">
      <h3 id="rating-title"><Icon name="up" />{T.satisfactionTitle}</h3>
      <strong className="stat__value">{formatPercent(rate)}</strong>
      {up + down > 0 && (
        <div className="home-meter" role="meter" aria-label="Helpful ratings" aria-valuenow={rate}
          aria-valuetext={T.satisfactionHint(up, down, days)}>
          <span style={{ width: `${100 * up / (up + down)}%` }} />
        </div>
      )}
      <span className="muted small">{T.satisfactionHint(up, down, days)}</span>
    </section>
  );
}

export default function HomePage() {
  const stats = useRequest(getStats, []);
  const waiting = useRequest(getWaitingCount, []);
  const s = stats.data;
  return (
    <div className="support-home">
      <PageTitle>{STRINGS.nav.home}</PageTitle>
      <section aria-labelledby="queue-title" aria-busy={stats.loading || waiting.loading}>
        <h2 id="queue-title">{T.attentionTitle}</h2>
        {s && (
          <p className="home-date" tabIndex={0} title={T.statsNote(s.time_zone)}>
            {formatDay(s.day)} · Casablanca <Icon name="info" />
          </p>
        )}
        <RequestStatus request={stats} loadingText={T.statsLoading} errorText={T.statsError} />
        <RequestStatus request={waiting} loadingText="Checking the team queue…"
          errorText={(reason) => `Could not load the team queue: ${reason}`} />
        <Queues stats={s} waiting={waiting.data} />
      </section>
      {s && (
        <>
          <Metrics stats={s} />
          <div className="home-insights">
            <HomeActivity day={s.day} zone={s.time_zone} today={s.conversations_today} />
            {s.satisfaction_days !== undefined && <Satisfaction stats={s} />}
          </div>
        </>
      )}
      <div className="home-resources">
        {s?.waiting_inquiries !== 0 && <NeedsAttention />}
        <LatestReport />
        <section className="card" aria-labelledby="quick-title">
          <h2 className="card__title" id="quick-title">{T.quickTitle}</h2>
          <ul className="row-list">
            {QUICK.map(([to, icon, text]) => (
              <li key={to}><Link className="quick__link" to={to}><Icon name={icon} />{text}</Link></li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
