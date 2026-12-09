import STRINGS from "../strings";

const T = STRINGS.documents;
const DATE = new Intl.DateTimeFormat(STRINGS.locale, { dateStyle: "medium", timeStyle: "short" });

function formatDate(iso) {
  const date = iso ? new Date(iso) : null;
  return date && !Number.isNaN(date.getTime()) ? DATE.format(date) : "—";
}

export default function DocumentsTable({ documents, onDelete, disabled }) {
  if (documents.length === 0) {
    return (
      <div className="empty">
        <h3>{T.emptyTitle}</h3>
        <p className="muted">{T.emptyText}</p>
      </div>
    );
  }
  return (
    <table className="table" aria-label={T.tableLabel}>
      <thead>
        <tr>
          <th scope="col">{T.colName}</th>
          <th scope="col" className="num">{T.colChunks}</th>
          <th scope="col">{T.colUpdated}</th>
          <th scope="col" className="actions"><span className="visually-hidden">{T.colActions}</span></th>
        </tr>
      </thead>
      <tbody>
        {documents.map((doc) => (
          <tr key={doc.id}>
            <td title={doc.title && doc.title !== doc.name ? doc.title : undefined}>{doc.name}</td>
            <td className="num">{doc.chunks}</td>
            <td>{formatDate(doc.updatedAt)}</td>
            <td className="actions">
              <button
                type="button"
                className="btn btn--small"
                onClick={() => onDelete(doc)}
                disabled={disabled}
                aria-label={T.deleteLabel(doc.name)}
              >
                {T.delete}
              </button>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
