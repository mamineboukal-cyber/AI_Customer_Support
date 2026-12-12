import { useState } from "react";
import { Link } from "react-router";
import STRINGS from "../strings";
import { listSavedAnswers } from "../api";
import { formatDate } from "../format";
import useRequest from "../useRequest";
import EmptyState from "./EmptyState";
import Notice from "./Notice";
import RequestStatus from "./RequestStatus";
import { SavedAnswerActions } from "./SavedAnswerDialogs";

const S = STRINGS.savedAnswers;

// The Documents page's second table: the admin answers saved to the knowledge base
// (GET /admin/saved-answers), each with Edit and Remove.
export default function SavedAnswersSection() {
  const request = useRequest(listSavedAnswers, []);
  const [notice, setNotice] = useState(null);
  const answers = request.data;

  function changed(message) {
    setNotice(message);
    request.reload();
  }

  return (
    <section className="card saved-answers" aria-labelledby="saved-title" aria-busy={request.loading}>
      <div className="card__head">
        <h2 className="card__title" id="saved-title">{S.title}</h2>
        {answers && <span className="muted">{S.count(answers.length)}</span>}
      </div>
      <p className="muted small saved-answers__intro">{S.intro}</p>
      <RequestStatus request={request} loadingText={S.loading} errorText={S.loadError} />
      {notice && <Notice kind="success" onDismiss={() => setNotice(null)}>{notice}</Notice>}

      {answers && answers.length === 0 && (
        <EmptyState icon="inquiries" title={S.emptyTitle}>
          <p className="muted">{S.emptyText}</p>
        </EmptyState>
      )}
      {answers && answers.length > 0 && (
        <table className="table" aria-label={S.tableLabel}>
          <thead>
            <tr>
              <th scope="col">{S.colQuestion}</th>
              <th scope="col">{S.colAnswer}</th>
              <th scope="col">{S.colUpdated}</th>
              <th scope="col" className="actions"><span className="visually-hidden">{S.colActions}</span></th>
            </tr>
          </thead>
          <tbody>
            {answers.map((a) => (
              <tr key={a.ledger_id}>
                <td>
                  <Link className="link" to={`/inquiries/${a.ledger_id}`} title={S.openQuestion(a.ledger_id)}>
                    {a.question}
                  </Link>
                </td>
                <td className="saved-answers__answer pre" dir="auto">{a.answer}</td>
                <td>{formatDate(a.updated_at)}</td>
                <td className="actions">
                  <SavedAnswerActions answer={a} onChanged={changed} labelled />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
