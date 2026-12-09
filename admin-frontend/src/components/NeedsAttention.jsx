import { Link } from "react-router";
import STRINGS from "../strings";
import { listInquiries } from "../api";
import useRequest from "../useRequest";
import Badge from "./Badge";
import RequestStatus from "./RequestStatus";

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
      {questions && questions.length === 0 && <p className="muted">{T.attentionEmpty}</p>}
      {questions && questions.length > 0 && (
        <>
          <ul className="plain-list home-list">
            {questions.slice(0, SHOWN).map((q) => (
              <li key={q.id}>
                <Link className="link" to={`/inquiries/${q.id}`}>{q.topic}</Link>
                <Badge tone="warning">{T.waitingBadge(q.waiting)}</Badge>
              </li>
            ))}
          </ul>
          <p className="card__foot">
            <Link className="link" to="/inquiries">
              {questions.length > SHOWN ? T.attentionMore(questions.length - SHOWN) : T.attentionAll}
            </Link>
          </p>
        </>
      )}
    </section>
  );
}
