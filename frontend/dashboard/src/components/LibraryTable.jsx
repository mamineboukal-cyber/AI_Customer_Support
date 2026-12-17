import STRINGS from "../strings";

const T = STRINGS.documents;

export default function LibraryTable({ labels, children }) {
  return (
    <table className="table library-table" aria-label={labels.tableLabel}>
      <thead>
        <tr>
          <th scope="col">{labels.colName ?? labels.colQuestion}</th>
          <th scope="col" className={labels.colChunks ? "num" : undefined}>{labels.colChunks ?? labels.colAnswer}</th>
          <th scope="col">{T.colUpdated}</th>
          <th scope="col" className="actions">{T.colActions}</th>
        </tr>
      </thead>
      <tbody>{children}</tbody>
    </table>
  );
}
