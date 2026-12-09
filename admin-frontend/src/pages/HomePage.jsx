import { Link } from "react-router";
import STRINGS from "../strings";
import { getStats } from "../api";
import { formatDay } from "../format";
import { casablancaHour } from "../weeks";
import useRequest from "../useRequest";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import StatCard from "../components/StatCard";
import Icon from "../components/Icon";
import NeedsAttention from "../components/NeedsAttention";
import LatestReport from "../components/LatestReport";

const T = STRINGS.home;
// The fields of GET /admin/stats, in the order shown.
const STATS = ["conversations_today", "handoffs_today", "inquiries_today", "waiting_inquiries", "documents"];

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

  return (
    <>
      <PageTitle>{STRINGS.nav.home}</PageTitle>

      <section className="banner" aria-label={greeting()}>
        <h2 className="banner__title">{greeting()}</h2>
        <p>{T.bannerText}</p>
        {s && (
          <p className="banner__sub">
            {T.bannerDay(formatDay(s.day))} {T.bannerWaiting(s.waiting_inquiries)}
          </p>
        )}
      </section>

      <section aria-label={T.statsLabel} aria-busy={stats.loading}>
        <RequestStatus request={stats} loadingText={T.statsLoading} errorText={T.statsError} />
        {s && (
          <>
            <div className="stats stats--home">
              {STATS.map((key) => (
                <StatCard key={key} label={T.stats[key]} value={s[key]} hint={T.statHints[key]} />
              ))}
            </div>
            <p className="muted small">{T.statsNote(s.time_zone)}</p>
          </>
        )}
      </section>

      <div className="home-grid">
        <NeedsAttention />
        <LatestReport />
        <section className="card" aria-labelledby="quick-title">
          <h2 className="card__title" id="quick-title">{T.quickTitle}</h2>
          <ul className="plain-list quick">
            <li><Link className="quick__link" to="/documents"><Icon name="upload" />{T.quickUpload}</Link></li>
            <li><Link className="quick__link" to="/inquiries"><Icon name="inquiries" />{T.quickInquiries}</Link></li>
            <li><Link className="quick__link" to="/settings"><Icon name="settings" />{T.quickSettings}</Link></li>
          </ul>
        </section>
      </div>
    </>
  );
}
