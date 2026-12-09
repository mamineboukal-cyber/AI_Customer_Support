// Every text the admin can see lives here, so the dashboard can be translated
// later (Arabic) by swapping this one object. `dir` will become "rtl" for Arabic.
const STRINGS = {
  locale: "en",
  dir: "ltr",

  appName: "MoroccoTech",
  appSubtitle: "Admin",
  documentTitle: (section) => `${section} · MoroccoTech Admin`,

  nav: {
    label: "Sections",
    home: "Home",
    inquiries: "Inquiries",
    conversations: "Conversations",
    documents: "Documents",
    settings: "Settings",
    reports: "Reports",
  },
  collapse: "Collapse",
  expand: "Expand sidebar",

  common: {
    retry: "Retry",
    cancel: "Cancel",
    back: "Back",
    none: "—",
    previous: "Previous",
    next: "Next",
    showing: (from, to, total) => `${from}–${to} of ${total}`,
  },

  comingSoon: "Coming soon",
  comingSoonText: "This section is not built yet.",

  documents: {
    intro: "The files the bot answers from. Upload a PDF to add or update one.",
    tableLabel: "Knowledge base documents",
    colName: "Name",
    colChunks: "Chunks",
    colUpdated: "Last updated",
    colActions: "Actions",
    count: (n) => (n === 1 ? "1 document" : `${n} documents`),
    loading: "Loading documents…",
    loadError: (reason) => `Could not load the documents: ${reason}`,
    retry: "Retry",
    emptyTitle: "No documents yet",
    emptyText: "Upload a PDF above: the bot can only answer from documents listed here.",
    delete: "Delete",
    deleteLabel: (name) => `Delete ${name}`,

    uploadTitle: "Upload a PDF",
    uploadHint: "One PDF at a time, at most 10 MB. A file with the same name replaces that document.",
    dropHere: "Drag and drop a PDF here, or",
    choose: "choose a file",
    uploading: (name) => `Uploading ${name}… Large files can take a minute.`,
    oneFileOnly: "Drop one file at a time.",
    uploadCreated: (name, chunks) => `Uploaded ${name}: new document, ${chunks} chunks.`,
    uploadUpdated: (name, chunks) => `Updated ${name}: the document was replaced, ${chunks} chunks.`,
    uploadSkipped: (name) => `Skipped ${name}: it is unchanged since the last upload.`,
    uploadError: (name, reason) => `${name} was not uploaded: ${reason}`,
    dismiss: "Dismiss",

    confirmTitle: "Delete this document?",
    confirmText: (name) =>
      `“${name}” and its chunks will be removed from the knowledge base, and the bot will stop using it.`,
    confirmKeepsFile: "The processed file stays on disk (in data/processed on the server).",
    confirmDelete: "Delete",
    cancel: "Cancel",
    deleting: "Deleting…",
    deleted: (name) => `Deleted ${name}.`,
    deleteError: (reason) => `Could not delete: ${reason}`,
  },

  // Roles and reply kinds as the API stores them (messages.role, messages.reply_kind).
  messages: {
    roles: { user: "Customer", assistant: "Bot", system: "System" },
    replyKinds: { normal: "Answer", inquiry: "Promised follow-up", handoff: "Handoff", error: "Error" },
    adminNote:
      "An answer sent by an admin is stored as a bot message, so it is shown as Bot here.",
    empty: "No messages.",
  },

  inquiries: {
    intro: "Questions the bot could not answer from the documents, and the customers waiting for an answer.",
    tableLabel: "Inquiries",
    showLabel: "Show",
    show: {
      waiting: "With customers waiting",
      all: "All questions",
      pending: "Pending",
      reviewed: "Reviewed",
      resolved: "Resolved",
      ignored: "Ignored",
    },
    sortLabel: "Order",
    sort: { newest: "Newest first", waiting: "Most customers waiting first" },
    colQuestion: "Question",
    colStatus: "Status",
    colWaiting: "Customers waiting",
    colFrequency: "Conversations that asked",
    colFirst: "First asked",
    colLast: "Last asked",
    count: (n) => (n === 1 ? "1 question" : `${n} questions`),
    loading: "Loading inquiries…",
    loadError: (reason) => `Could not load the inquiries: ${reason}`,
    emptyWaiting: "No customer is waiting for an answer.",
    emptyFiltered: "No question matches this filter.",

    status: { pending: "Pending", reviewed: "Reviewed", resolved: "Resolved", ignored: "Ignored" },
    statusHelp: {
      pending: "No admin has answered it yet.",
      reviewed: "An admin has answered it; there is no approved answer yet.",
      resolved: "An approved answer exists.",
      ignored: "New customers who ask it get the handoff notice instead of a promise of an answer.",
    },
  },

  // api.js errors that do not come with the server's own text
  errors: {
    network: "the server could not be reached. Is the API running on 127.0.0.1:8000?",
    http: (status) => `the server answered HTTP ${status}`,
    unexpected: "the server sent an unexpected response",
  },
};

export default STRINGS;
