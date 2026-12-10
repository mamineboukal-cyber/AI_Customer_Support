import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import STRINGS from "../strings";
import { getInquiry } from "../api";
import { formatDate, formatNumber } from "../format";
import useRequest from "../useRequest";
import PageTitle from "../components/PageTitle";
import RequestStatus from "../components/RequestStatus";
import QuestionStatus from "../components/QuestionStatus";
import Facts from "../components/Facts";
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
          <section className="card" aria-label={T.question}>
            <blockquote className="topic">{q.topic}</blockquote>
            <Facts
              items={[
                [T.factStatus, <><QuestionStatus status={q.status} /> <span className="muted small">{T.statusHelp[q.status]}</span></>],
                [T.colWaiting, formatNumber(q.waiting)],
                [T.colFrequency, formatNumber(q.frequency)],
                [T.colFirst, formatDate(q.first_asked)],
                [T.colLast, formatDate(q.last_asked)],
                [T.factReviewed, q.reviewed_at ? formatDate(q.reviewed_at) : undefined],
                [
                  T.factApproved,
                  q.approved_answer ? (
                    <div className="approved">
                      <span className="pre">{q.approved_answer}</span>
                      <SavedAnswerActions
                        answer={{ ledger_id: q.id, question: q.topic, answer: q.approved_answer }}
                        onChanged={savedChanged}
                      />
                    </div>
                  ) : (
                    T.noApproved
                  ),
                ],
              ]}
            />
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
