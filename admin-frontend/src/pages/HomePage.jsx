import { Link } from "react-router";
import STRINGS from "../strings";
import { getStats, getWaitingCount } from "../api";
import { formatDay, formatNumber, formatPercent } from "../format";
import { casablancaHour } from "../weeks";
import useRequest from "../useRequest";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import StatCard from "../components/StatCard";
import Icon from "../components/Icon";
import NeedsAttention from "../components/NeedsAttention";
import LatestReport from "../components/LatestReport";
import BannerArt from "../components/BannerArt";

const T = STRINGS.home;
// The fields of GET /admin/stats, in the order shown, each with its icon and accent.
const STATS = [
  { key: "conversations_today", icon: "conversations", tone: "blue" },
  { key: "handoffs_today", icon: "handoff", tone: "violet" },
  { key: "inquiries_today", icon: "clock", tone: "amber" },
  { key: "waiting_inquiries", icon: "hourglass", tone: "rose" },
  { key: "documents", icon: "documents", tone: "teal" },
  // newer servers only: hidden when the field is missing, shown when it is 0
  { key: "messages_today", icon: "conversations", tone: "blue" },
  { key: "errors_today", icon: "handoff", tone: "rose" },
  { key: "new_waiting_today", icon: "hourglass", tone: "amber" },
];
const QUICK = [
  { to: "/documents", icon: "upload", text: T.quickUpload },
  { to: "/inquiries", icon: "inquiries", text: T.quickInquiries },
  { to: "/settings", icon: "settings", text: T.quickSettings },
];

function greeting() {
  const hour = casablancaHour();
  if (hour >= 5 && hour < 12) return T.greeting.morning;
  if (hour >= 12 && hour < 18) return T.greeting.afternoon;
  return T.greeting.evening;
}

// Read only: every request here is a GET, every action is a link to another section.
// Each card loads on its own, so one failing request does not hide the others.
export default function HomePage() {
  const stats = useRequest(getStats, []);
  const s = stats.data;
  const waiting = useRequest(getWaitingCount, []);

  return (
    <>
      <PageTitle>{STRINGS.nav.home}</PageTitle>

      <section className="banner" aria-label={greeting()}>
        <div className="banner__text">
          <h2 className="banner__title">{greeting()}</h2>
          <p>{T.bannerText}</p>
          {s && (
            <p className="banner__sub">
              {T.bannerDay(formatDay(s.day))} {T.bannerWaiting(s.waiting_inquiries)}
            </p>
          )}
        </div>
        <BannerArt />
      </section>

      <section aria-label={T.statsLabel} aria-busy={stats.loading}>
        <RequestStatus request={stats} loadingText={T.statsLoading} errorText={T.statsError} />
        {(s || waiting.data !== null) && (
          <>
            <div className="stats stats--home">
              {s && STATS.filter(({ key }) => s[key] !== undefined).map(({ key, icon, tone }) => (
                <StatCard key={key} label={T.stats[key]} value={s[key]} hint={T.statHints[key]} icon={icon} tone={tone} />
              ))}
              {/* newer servers only: the share of 👍 among the ratings of the last days */}
              {s && s.satisfaction_days !== undefined && (
                <StatCard
                  label={T.satisfactionTitle}
                  display={formatPercent(s.satisfaction_rate)}
                  hint={T.satisfactionHint(s.ratings_up ?? 0, s.ratings_down ?? 0, s.satisfaction_days)}
                  icon="check"
                  tone="teal"
                />
              )}
              {/* hidden while loading, on an older server without the route (null) and on any error */}
              {waiting.data !== null && (
                <StatCard label={T.waitingTitle} value={waiting.data} hint={T.waitingHint} icon="handoff" tone="violet" to="/conversations?mode=waiting_human" />
              )}
            </div>
            {s && <p className="muted small">{T.statsNote(s.time_zone)}</p>}
          </>
        )}
      </section>

      <div className="home-grid">
        <NeedsAttention />
        <LatestReport />
        <section className="card" aria-labelledby="quick-title">
          <h2 className="card__title" id="quick-title">{T.quickTitle}</h2>
          <ul className="row-list quick">
            {QUICK.map(({ to, icon, text }) => (
              <li key={to}>
                <Link className="quick__link" to={to}>
                  <span className="quick__icon"><Icon name={icon} /></span>
                  <span className="quick__text">{text}</span>
                  <span className="row-list__chevron"><Icon name="chevron" size={18} /></span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </>
  );
}
