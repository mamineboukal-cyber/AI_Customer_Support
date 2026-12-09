import { useCallback, useEffect, useRef, useState } from "react";
import STRINGS from "../strings";
import { deleteDocument, listDocuments, uploadDocument } from "../api";
import PageTitle from "../components/PageTitle";
import UploadBox from "../components/UploadBox";
import DocumentsTable from "../components/DocumentsTable";
import ConfirmDialog from "../components/ConfirmDialog";
import Notice from "../components/Notice";

const T = STRINGS.documents;

const UPLOAD_NOTICE = {
  created: (r) => ({ kind: "success", text: T.uploadCreated(r.filename, r.chunks) }),
  updated: (r) => ({ kind: "success", text: T.uploadUpdated(r.filename, r.chunks) }),
  skipped: (r) => ({ kind: "info", text: T.uploadSkipped(r.filename) }),
};

export default function DocumentsPage() {
  const [documents, setDocuments] = useState(null); // null until the first list arrives
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(null);
  const [uploading, setUploading] = useState(null); // file name while uploading
  const [notice, setNotice] = useState(null); // {kind, text}: last upload or delete result
  const [pendingDelete, setPendingDelete] = useState(null); // the document in the dialog
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState(null);
  const latest = useRef(0); // only the newest list request may update the table

  const load = useCallback(async () => {
    const id = ++latest.current;
    setLoading(true);
    setLoadError(null);
    try {
      const docs = await listDocuments();
      if (id === latest.current) setDocuments(docs);
    } catch (error) {
      if (id === latest.current) setLoadError(error.message);
    } finally {
      if (id === latest.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function upload(file) {
    setUploading(file.name);
    setNotice(null);
    try {
      const result = await uploadDocument(file);
      setNotice(UPLOAD_NOTICE[result.status](result));
    } catch (error) {
      setNotice({ kind: "error", text: T.uploadError(file.name, error.message) });
    } finally {
      setUploading(null);
    }
    // Also after an error: a failure late in ingestion can still have changed the document.
    load();
  }

  async function confirmDelete() {
    const doc = pendingDelete;
    setDeleting(true);
    setDeleteError(null);
    try {
      await deleteDocument(doc.id);
      setPendingDelete(null);
      setNotice({ kind: "success", text: T.deleted(doc.name) });
    } catch (error) {
      setDeleteError(T.deleteError(error.message));
    } finally {
      setDeleting(false);
    }
    load();
  }

  const cancelDelete = useCallback(() => {
    setPendingDelete(null);
    setDeleteError(null);
  }, []);

  return (
    <>
      <PageTitle>{STRINGS.nav.documents}</PageTitle>
      <p className="page__intro">{T.intro}</p>

      <UploadBox
        uploading={uploading}
        onFile={upload}
        onTooMany={() => setNotice({ kind: "error", text: T.oneFileOnly })}
      />
      {notice && (
        <Notice kind={notice.kind} onDismiss={() => setNotice(null)}>
          {notice.text}
        </Notice>
      )}

      <section className="card documents-list" aria-labelledby="documents-title" aria-busy={loading}>
        <div className="card__head">
          <h2 className="card__title" id="documents-title">{T.tableLabel}</h2>
          {documents && <span className="muted">{T.count(documents.length)}</span>}
        </div>

        {loading && documents === null && <p className="muted" role="status">{T.loading}</p>}
        {loadError && (
          <Notice kind="error">
            {T.loadError(loadError)}{" "}
            <button type="button" className="btn btn--small" onClick={load}>{T.retry}</button>
          </Notice>
        )}
        {documents && (
          <DocumentsTable documents={documents} onDelete={setPendingDelete} disabled={uploading !== null} />
        )}
      </section>

      {pendingDelete && (
        <ConfirmDialog
          title={T.confirmTitle}
          confirmLabel={deleting ? T.deleting : T.confirmDelete}
          cancelLabel={T.cancel}
          busy={deleting}
          onConfirm={confirmDelete}
          onCancel={cancelDelete}
        >
          <p>{T.confirmText(pendingDelete.name)}</p>
          <p className="muted">{T.confirmKeepsFile}</p>
          {deleteError && <Notice kind="error">{deleteError}</Notice>}
        </ConfirmDialog>
      )}
    </>
  );
}
