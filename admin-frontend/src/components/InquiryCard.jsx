import { Link } from "react-router";
import STRINGS from "../strings";
import { formatDate } from "../format";
import Badge from "./Badge";
import Icon from "./Icon";
import InfoTip from "./InfoTip";
import MessageList from "./MessageList";

const T = STRINGS.inquiries;
const TONES = { waiting: "warning", answered: "danger", delivered: "success" };

// The admin's answer to this customer and what happened to it, in one box: the
// result is written in words, the colour only repeats it.
function AnswerBlock({ inquiry: i }) {
  const delivered = i.status === "delivered";
  return (
    <div className={`answer-block answer-block--${delivered ? "success" : "danger"}`}>
      <div className="answer-block__head">
        <span className="answer-block__label">{T.adminAnswer}</span>
        <span className="muted small">{T.answeredOn(formatDate(i.answered_at))}</span>
      </div>
      <blockquote className="answer-block__quote pre">{i.admin_answer}</blockquote>
      <p className="answer-block__result">
        <Icon name={delivered ? "check" : "alert"} size={18} />
        {delivered ? (
          <strong>{T.resultDelivered}</strong>
        ) : (
          <span>
            <strong>{T.resultNotDelivered}</strong> {i.not_delivered_reason}
          </span>
        )}
      </p>
    </div>
  );
}

// One customer conversation waiting on (or answered for) a question.
export default function InquiryCard({ inquiry: i }) {
  // "link": the server saved which message raised the inquiry; otherwise (or on an older server) it was matched by time.
  const linked = i.trigger_method === "link";
  const knowsAdmin = i.messages.some((m) => typeof m.by_admin === "boolean");
  return (
    <article className="inquiry" aria-label={T.inquiryLabel(i.inquiry_id)}>
      <div className="inquiry__head">
        <h3 className="card__title">
          {i.visitor_id ? (
            <Link className="link" to={`/conversations/visitors/${i.visitor_id}`} title={i.visitor_id}>
              {T.visitorShort(i.visitor_id)}
            </Link>
          ) : (
            T.noVisitor
          )}
        </h3>
        <Badge tone={TONES[i.status] ?? "neutral"}>{T.inquiryStatus[i.status] ?? i.status}</Badge>
        <span className="inquiry__meta">
          <Link className="link" to={`/conversations/${i.conversation_id}`}>{T.conversationLink(i.conversation_id)}</Link>
          <span aria-hidden="true">·</span>
          <time dateTime={i.created_at}>{T.askedOn(formatDate(i.created_at))}</time>
        </span>
      </div>
      {i.status !== "waiting" && <AnswerBlock inquiry={i} />}
      <div className="subhead subhead--with-tip">
        <h4>{T.aroundTitle}</h4>
        <InfoTip label={linked ? T.aroundInfoLinked : T.aroundInfo}>
          {linked ? T.aroundNoteLinked : T.aroundNote}{knowsAdmin ? "" : ` ${STRINGS.messages.adminNote}`}
        </InfoTip>
      </div>
      <MessageList messages={i.messages} triggeredLabel={linked ? T.triggeredLinked : T.triggered} showAdminNote={false} />
    </article>
  );
}
