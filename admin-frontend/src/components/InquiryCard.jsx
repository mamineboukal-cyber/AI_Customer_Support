import { Link } from "react-router";
import STRINGS from "../strings";
import { formatDate } from "../format";
import Badge from "./Badge";
import Facts from "./Facts";
import MessageList from "./MessageList";

const T = STRINGS.inquiries;
const TONES = { waiting: "warning", answered: "danger", delivered: "success" };

// One customer conversation waiting on (or answered for) a question.
export default function InquiryCard({ inquiry: i }) {
  const answered = i.status !== "waiting";
  return (
    <article className="inquiry">
      <div className="card__head">
        <h3 className="card__title">{T.inquiryTitle(i.inquiry_id)}</h3>
        <Badge tone={TONES[i.status] ?? "neutral"}>{T.inquiryStatus[i.status] ?? i.status}</Badge>
      </div>
      <Facts
        items={[
          [T.factAsked, formatDate(i.created_at)],
          [T.factConversation, <Link className="link" to={`/conversations/${i.conversation_id}`}>{T.conversationLink(i.conversation_id)}</Link>],
          [
            T.factVisitor,
            i.visitor_id ? (
              <Link className="link mono" to={`/conversations/visitors/${i.visitor_id}`}>{i.visitor_id}</Link>
            ) : (
              T.noVisitor
            ),
          ],
          [T.factAdminAnswer, answered ? <span className="pre">{i.admin_answer}</span> : undefined],
          [T.factAnsweredAt, answered ? formatDate(i.answered_at) : undefined],
          [T.factDeliveredAt, i.delivered_at ? formatDate(i.delivered_at) : undefined],
          [T.factNotDelivered, i.not_delivered_reason ?? undefined],
        ]}
      />
      <h4 className="subhead">{T.aroundTitle}</h4>
      <p className="muted small">{T.aroundNote}</p>
      <MessageList messages={i.messages} triggeredLabel={T.triggered} />
    </article>
  );
}
