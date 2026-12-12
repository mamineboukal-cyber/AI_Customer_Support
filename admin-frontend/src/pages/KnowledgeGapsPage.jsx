import { Link, useSearchParams } from "react-router";
import STRINGS from "../strings";
import { getKnowledgeGaps } from "../api";
import { formatDate } from "../format";
import useRequest from "../useRequest";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import EmptyState from "../components/EmptyState";
import Badge from "../components/Badge";
import InfoTip from "../components/InfoTip";

const T = STRINGS.gaps;
const PERIODS = ["7", "30", "90"];
const REASON_TONES = { inquiry: "warning", handoff: "accent", thumbs_down: "danger" };

function Reasons({ reasons, counts }) {
  const shown = Object.keys(REASON_TONES).filter((r) => (counts ? counts[r] > 0 : reasons.includes(r)));
  return shown.map((r) => (
    <Badge key={r} tone={REASON_TONES[r]}>
      {T.reasons[r]}{counts && counts[r] > 1 ? ` ×${counts[r]}` : ""}
    </Badge>
  ));
}

// One topic: how often it came up and why, then its questions (folded), each linking
// to its conversation, and the inquiry to answer when there is one.
function Gap({ gap }) {
  const more = gap.count - gap.questions.length;
  return (
    <li className="card gap">
      <div className="gap__head">
        <h3 className="gap__topic">{gap.topic}</h3>
        <span className="gap__count">
          <span>{T.asked(gap.count)}</span> <InfoTip label={T.countsLabel}>{T.countsHelp}</InfoTip>
        </span>
      </div>
      <div className="gap__facts">
        <Reasons counts={gap.reasons} />
        <span className="muted small">
          {T.conversations(gap.conversations)}, {T.lastAsked(formatDate(gap.last_asked_at))}
        </span>
      </div>
      {gap.ledger_ids.length > 0 && (
        <p className="gap__links">
          {gap.ledger_ids.map((id) => (
            <Link key={id} to={`/inquiries/${id}`}>{T.openInquiry}</Link>
          ))}
        </p>
      )}
      <details className="gap__questions">
        <summary>{T.questions}</summary>
        <ul className="gap__list">
          {gap.questions.map((q, index) => (
            <li key={`${q.conversation_id}-${q.message_id ?? index}`} className="gap__question">
              <span className="gap__text">{q.text}</span>
              <span className="gap__meta">
                <Reasons reasons={q.reasons} />
                <time dateTime={q.asked_at}>{formatDate(q.asked_at)}</time>
                <Link to={`/conversations/${q.conversation_id}`}>{T.openConversation}</Link>
              </span>
            </li>
          ))}
        </ul>
        {more > 0 && <p className="muted small">{T.more(more)}</p>}
      </details>
    </li>
  );
}

export default function KnowledgeGapsPage() {
  const [params, setParams] = useSearchParams();
  const days = PERIODS.includes(params.get("days")) ? params.get("days") : "30";
  const request = useRequest(() => getKnowledgeGaps(days), [days]);
  const data = request.data;

  function change(value) {
    const next = new URLSearchParams(params);
    next.set("days", value);
    setParams(next);
  }

  return (
    <>
      <PageTitle>{STRINGS.nav.gaps}</PageTitle>
      <p className="page__intro">{T.intro}</p>

      <section aria-labelledby="gaps-title" aria-busy={request.loading}>
        <div className="card__head">
          <h2 className="card__title" id="gaps-title">{T.listLabel}</h2>
          {data && <span className="muted">{T.count(data.groups.length, data.total)}</span>}
        </div>
        <div className="toolbar">
          <label>
            {T.periodLabel}{" "}
            <select value={days} onChange={(e) => change(e.target.value)}>
              {PERIODS.map((key) => (
                <option key={key} value={key}>{T.periods[key]}</option>
              ))}
            </select>
          </label>
        </div>

        <RequestStatus request={request} loadingText={T.loading} errorText={T.loadError} />

        {data && data.groups.length === 0 && (
          <EmptyState icon="check">
            <p className="muted">{T.empty}</p>
          </EmptyState>
        )}
        {data && data.groups.length > 0 && (
          <>
            {data.grouping === "exact" && <p className="muted small">{T.exactNote}</p>}
            {data.truncated && <p className="muted small">{T.truncated(data.total)}</p>}
            <ol className="gaps" aria-label={T.listLabel}>
              {data.groups.map((gap, index) => (
                <Gap key={`${gap.topic}-${index}`} gap={gap} />
              ))}
            </ol>
          </>
        )}
      </section>
    </>
  );
}
