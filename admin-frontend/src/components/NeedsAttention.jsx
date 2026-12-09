import { Link } from "react-router";
import STRINGS from "../strings";
import { listInquiries } from "../api";
import useRequest from "../useRequest";
import Badge from "./Badge";
import RequestStatus from "./RequestStatus";
import EmptyState from "./EmptyState";
import Icon from "./Icon";

const T = STRINGS.home;
const SHOWN = 5;

// The waiting questions in the API's order (most customers waiting first).
export default function NeedsAttention() {
  const request = useRequest(() => listInquiries("waiting"), []);
  const questions = request.data;

  return (
    <section className="card" aria-labelledby="attention-title" aria-busy={request.loading}>
      <h2 className="card__title" id="attention-title">{T.attentionTitle}</h2>
      <RequestStatus request={request} loadingText={T.attentionLoading} errorText={T.attentionError} />
      {questions && questions.length === 0 && (
        <EmptyState icon="check">
          <p className="muted">{T.attentionEmpty}</p>
        </EmptyState>
      )}
      {questions && questions.length > 0 && (
        <>
          {/* the whole row is clickable: the link covers it (see .row-list__link) */}
          <ul className="row-list">
            {questions.slice(0, SHOWN).map((q) => (
              <li key={q.id} className="row-list__item">
                <span className="dot dot--warning" aria-hidden="true" />
                <Link className="row-list__link" to={`/inquiries/${q.id}`}>{q.topic}</Link>
                <Badge tone="warning">{T.waitingBadge(q.waiting)}</Badge>
                <span className="row-list__chevron"><Icon name="chevron" size={18} /></span>
              </li>
            ))}
          </ul>
          <p className="card__foot">
            <Link className="foot-link" to="/inquiries">
              {questions.length > SHOWN ? T.attentionMore(questions.length - SHOWN) : T.attentionAll}
            </Link>
          </p>
        </>
      )}
    </section>
  );
}
