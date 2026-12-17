import LibraryTable from "./LibraryTable";
import STRINGS from "../strings";
import Timestamp from "./Timestamp";
import EmptyState from "./EmptyState";

const T = STRINGS.documents;

export default function DocumentsTable({ documents, onDelete, disabled }) {
  if (documents.length === 0) {
    return (
      <EmptyState icon="documents" title={T.emptyTitle}>
        <p className="muted">{T.emptyText}</p>
      </EmptyState>
    );
  }
  return (
    <LibraryTable labels={T}>
      {documents.map((doc) => (
        <tr key={doc.id}>
          <td title={doc.title && doc.title !== doc.name ? doc.title : undefined}>{doc.name}</td>
          <td data-label={T.colChunks} className="num">{doc.chunks}</td>
          <td data-label={T.colUpdated}><Timestamp iso={doc.updatedAt} /></td>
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
    </LibraryTable>
  );
}
