import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import STRINGS from "../strings";
import { getInquiry } from "../api";
import Timestamp from "../components/Timestamp";
import useRequest from "../useRequest";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import QuestionStatus from "../components/QuestionStatus";
import InquiryCard from "../components/InquiryCard";
import AnswerForm from "../components/AnswerForm";
import StatusActions from "../components/StatusActions";
import Notice from "../components/Notice";
import { SavedAnswerActions } from "../components/SavedAnswerDialogs";

const T = STRINGS.inquiries;

export default function InquiryPage() {
  const { id } = useParams();
  const request = useRequest(() => getInquiry(id), [id]);
  const q = request.data;
  const [savedNotice, setSavedNotice] = useState(null); // after an edit or remove
  useEffect(() => setSavedNotice(null), [id]); // another question: not its notice

  function savedChanged(message) {
    setSavedNotice(message);
    request.reload();
  }

  return (
    <>
      <Link className="back" to="/inquiries">← {T.back}</Link>
      <PageTitle>{T.detailTitle(id)}</PageTitle>
      <RequestStatus request={request} loadingText={T.detailLoading} errorText={T.detailError} />

      {q && (
        <>
          <section className="card summary" aria-label={T.question}>
            <blockquote className="topic">{q.topic}</blockquote>
            <div className="summary__line">
              <QuestionStatus status={q.status} />
              <span className="muted small">{T.statusHelp[q.status]}</span>
            </div>
            <ul className="summary__facts">
              <li>
                <strong>
                  {q.status === "ignored" && q.waiting > 0 ? T.waitingIgnored(q.waiting) : T.waitingCount(q.waiting)}
                </strong>
              </li>
              {q.frequency !== q.inquiries.length && <li>{T.askedIn(q.frequency, q.inquiries.length)}</li>}
              {q.reviewed_at && <li><Timestamp iso={q.reviewed_at} label={T.reviewedOn} /></li>}
            </ul>
            {q.approved_answer ? (
              <div className="answer-block answer-block--accent">
                <div className="answer-block__head">
                  <span className="answer-block__label">{T.factApproved}</span>
                  <span className="muted small">{T.approvedHelp}</span>
                </div>
                <blockquote className="answer-block__quote pre">{q.approved_answer}</blockquote>
                <SavedAnswerActions
                  answer={{ ledger_id: q.id, question: q.topic, answer: q.approved_answer }}
                  onChanged={savedChanged}
                />
              </div>
            ) : (
              <p className="muted small summary__none">
                {T.factApproved}: <span>{T.noApproved}</span>
              </p>
            )}
            {savedNotice && <Notice kind="success" onDismiss={() => setSavedNotice(null)}>{savedNotice}</Notice>}
          </section>

          <AnswerForm question={q} onDone={request.reload} />
          <StatusActions question={q} onDone={request.reload} />

          <section className="card" aria-labelledby="customers-title">
            <h2 className="card__title" id="customers-title">{T.customersTitle(q.inquiries.length)}</h2>
            {q.inquiries.length === 0 && <p className="muted">{T.noCustomers}</p>}
            {q.inquiries.map((i) => (
              <InquiryCard key={i.inquiry_id} inquiry={i} />
            ))}
          </section>
        </>
      )}
    </>
  );
}
