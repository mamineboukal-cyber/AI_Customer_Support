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

  // The signed-in admin, top right. A placeholder until Google sign-in gives a name and photo.
  topbar: {
    initial: "A",
    accountLabel: "Signed-in admin (sign-in is not set up yet)",
  },

  common: {
    retry: "Retry",
    cancel: "Cancel",
    back: "Back",
    none: "—",
    previous: "Previous",
    next: "Next",
    sending: "Sending…",
    dismiss: "Dismiss",
    showing: (from, to, total) => `${from}–${to} of ${total}`,
  },


  savedAnswers: {
    title: "Saved answers",
    intro:
      "Admin answers saved to the knowledge base from Inquiries. The bot finds them like the documents and uses them for every customer who asks something similar.",
    tableLabel: "Saved answers",
    colQuestion: "Question",
    colAnswer: "Answer",
    colUpdated: "Last updated",
    colActions: "Actions",
    count: (n) => (n === 1 ? "1 saved answer" : `${n} saved answers`),
    loading: "Loading the saved answers…",
    loadError: (reason) => `Could not load the saved answers: ${reason}`,
    emptyTitle: "No saved answers yet",
    emptyText:
      "When you answer a question in Inquiries, tick “Also save this answer to the knowledge base”. The answer is then listed here, and the bot uses it for future customers who ask something similar.",
    openQuestion: (id) => `Open question ${id}`,
    edit: "Edit",
    editLabel: (question) => `Edit the saved answer to “${question}”`,
    remove: "Remove",
    removeLabel: (question) => `Remove the saved answer to “${question}”`,

    editTitle: "Edit the saved answer?",
    editQuestion: (question) => `Question: ${question}`,
    editField: "Saved answer",
    editText:
      "The bot will use the new text for all future customers who ask something similar. Customers who already got a reply keep it.",
    confirmEdit: "Save the new text",
    editing: "Saving…",
    edited: "The saved answer was updated.",
    editError: (reason) => `Not saved: ${reason}`,

    removeTitle: "Remove this saved answer?",
    removeText: (question) =>
      `The bot will stop using the answer to “${question}”. Customers who ask it again will be promised an answer, as before. Customers who already got a reply keep it.`,
    confirmRemove: "Remove",
    removing: "Removing…",
    removed: "The saved answer was removed.",
    removeError: (reason) => `Not removed: ${reason}`,

    counter: (n, max) => `${n} / ${max}`,
    overLimit: "over the limit",
  },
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
    adminLabel: "Admin",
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

    back: "All inquiries",
    detailTitle: (id) => `Question ${id}`,
    detailLoading: "Loading the question…",
    detailError: (reason) => `Could not load the question: ${reason}`,
    question: "Question",
    waitingCount: (n) => (n === 0 ? "No customer waiting" : n === 1 ? "1 customer waiting" : `${n} customers waiting`),
    askedIn: (n, listed) => `Asked in ${n} ${n === 1 ? "conversation" : "conversations"} (${listed} listed below)`,
    reviewedOn: (date) => `Reviewed or ignored ${date}`,
    factApproved: "Approved answer",
    approvedHelp: "Saved to the knowledge base: the bot uses it for later customers.",
    noApproved: "None yet",

    customersTitle: (n) => `Customers who asked (${n})`,
    noCustomers: "No conversation is linked to this question.",
    inquiryLabel: (id) => `Inquiry ${id}`,
    inquiryStatus: { waiting: "Waiting", answered: "Answered, not delivered", delivered: "Delivered" },
    visitorShort: (id) => `Visitor ${id.slice(0, 8)}`,
    askedOn: (date) => `asked ${date}`,
    conversationLink: (id) => `Conversation ${id}`,
    noVisitor: "No visitor",
    adminAnswer: "Admin answer",
    answeredOn: (date) => `answered ${date}`,
    resultDelivered: "Delivered: the reply is in the customer's chat.",
    resultNotDelivered: "Not delivered:",
    aroundTitle: "Conversation around this question",
    aroundInfo: "How the marked message is found",
    aroundNote:
      "The server finds the message by time: the first customer message saved at or after the inquiry. The marked message is probably the one that raised this question, with up to 3 messages before and after it.",
    aroundInfoLinked: "How the marked message is known",
    aroundNoteLinked:
      "The server saved which customer message raised this question when it was asked, so the marked message is exactly that one, with up to 3 messages before and after it.",
    triggeredLinked: "Raised this question",
    triggered: "Probably raised this question (matched by time)",

    answerTitle: "Answer the waiting customers",
    answerLabel: "Your answer",
    answerHint:
      "Write the facts in plain words. For each waiting customer the bot writes a reply from your answer, in the customer's language.",
    answerNobody: "No customer is waiting on this question, so there is nothing to send.",
    send: "Send…",
    confirmSendTitle: "Send this answer?",
    confirmSendText: (n) =>
      n === 1
        ? "The bot will write a reply from your answer for the 1 waiting customer and add it to their chat, where they will see it. This cannot be undone."
        : `The bot will write a reply from your answer for each of the ${n} waiting customers and add it to their chat, where they will see it. This cannot be undone.`,
    confirmSendGuard:
      "A customer gets nothing when the bot finds that your answer does not cover the question, or when its reply would add a number that is not in your answer.",
    confirmSend: (n) => (n === 1 ? "Send to 1 customer" : `Send to ${n} customers`),
    sending: "Sending… one model call per customer, this can take a while.",
    answerError: (reason) => `The answer was not sent: ${reason}`,
    answerMaybe: "The connection failed during sending: the page was reloaded to show what the server did.",
    answerResult: (delivered, total) => `Delivered to ${delivered} of ${total} waiting ${total === 1 ? "customer" : "customers"}.`,
    resultStatus: { delivered: "Delivered", not_covered: "Not covered", failed: "Failed", skipped: "Skipped" },
    resultReply: "Reply sent",
    resultReason: "Reason",
    saveLabel: "Also save this answer to the knowledge base",
    saveHelp:
      "The bot will then use it for ALL future customers who ask something similar, not only the ones waiting now. Keep it free of personal data (names, phone numbers, order details) and of facts that expire (a promotion's end date, today's stock).",
    confirmSaveYes:
      "It will also be saved to the knowledge base: the bot will use it for all future customers who ask something similar.",
    confirmSaveNo: "It will not be saved to the knowledge base: only the customers waiting now get a reply.",
    answerNotSaved: (reason) => `Not saved to the knowledge base: ${reason}.`,
    answerSaved:
      "Saved to the knowledge base: the bot will use this answer for future customers who ask something similar. Edit or remove it under Approved answer, or in Documents.",

    actionsTitle: "Status",
    ignore: "Ignore this question",
    ignoreHelp:
      "New customers who ask it will get the handoff notice instead of a promise of an answer.",
    confirmIgnoreTitle: "Ignore this question?",
    confirmIgnoreText:
      "New customers who ask it will get the handoff notice instead of a promise of an answer.",
    confirmIgnoreWaiting: (n) =>
      n === 0
        ? "No customer is waiting on it now."
        : `The ${n} ${n === 1 ? "customer" : "customers"} already waiting stay waiting: you can still answer them.`,
    confirmIgnore: "Ignore",
    restore: "Set back to pending",
    restoreHelp: "New customers who ask it will again be promised an answer.",
    requeue: (n) => `Retry the ${n} undelivered ${n === 1 ? "answer" : "answers"}`,
    requeueHelp:
      "Puts the customers whose answer was not delivered back to waiting; then send an answer again. Delivered answers are never sent twice.",
    noActions: "A resolved question cannot be ignored or set back to pending.",
    working: "Saving…",
    ignored: "The question is now ignored.",
    restored: "The question is pending again.",
    requeued: (n) => `${n} ${n === 1 ? "customer is" : "customers are"} waiting again: send an answer above.`,
    actionError: (reason) => `Not changed: ${reason}`,

    status: { pending: "Pending", reviewed: "Reviewed", resolved: "Resolved", ignored: "Ignored" },
    statusHelp: {
      pending: "No admin has answered it yet.",
      reviewed: "An admin has answered it; there is no approved answer yet.",
      resolved: "An approved answer exists.",
      ignored: "New customers who ask it get the handoff notice instead of a promise of an answer.",
    },
  },

  conversations: {
    intro: "Every conversation with the bot, grouped by visitor (one browser). Read only.",
    visitorsLabel: "Visitors",
    colVisitor: "Visitor",
    colConversations: "Conversations",
    colMessages: "Messages",
    colHandoffs: "Handoffs",
    colInquiries: "Inquiries",
    colFirstActivity: "First activity",
    colLastActivity: "Last activity",
    visitorsLoading: "Loading visitors…",
    visitorsError: (reason) => `Could not load the visitors: ${reason}`,
    noVisitors: "No visitors yet: nobody has used the chat.",
    noVisitorGroup: "No visitor (older conversations)",
    noVisitorHelp:
      "Conversations from before visitors were recorded, or whose visitor was removed, have no visitor: they are listed together.",
    visitorShort: (id) => id.slice(0, 8),
    pageLabel: "Pages",
    pageInfo: (from, to, total) => `${from}–${to} of ${total}`,
    beyondEnd: "There is nothing on this page.",
    firstPage: "Go to the first page",

    back: "All visitors",
    visitorTitle: (id) => `Visitor ${id.slice(0, 8)}`,
    noVisitorTitle: "Conversations without a visitor",
    visitorId: "Visitor id",
    visitorLoading: "Loading the conversations…",
    visitorError: (reason) => `Could not load the conversations: ${reason}`,
    conversationsLabel: "Conversations",
    conversationsCount: (n) => (n === 1 ? "1 conversation" : `${n} conversations`),
    noConversations: "This visitor has no conversations yet.",
    noAnonymous: "Every conversation has a visitor.",
    colConversation: "Conversation",
    colPreview: "First customer message",
    colFirstMessage: "First message",
    colLastMessage: "Last message",
    noPreview: "(no customer message)",
    conversationLink: (id) => `Conversation ${id}`,

    conversationTitle: (id) => `Conversation ${id}`,
    conversationLoading: "Loading the conversation…",
    conversationError: (reason) => `Could not load the conversation: ${reason}`,
    backToVisitor: "This visitor's conversations",
    backToAnonymous: "Conversations without a visitor",
    session: "Session id",
    visitor: "Visitor",
    noVisitor: "No visitor",
    startedAt: "Started at",
    messagesTitle: (n) => `Messages (${n})`,
    inquiriesTitle: "Inquiries raised in this conversation",
    noInquiries: "None.",
  },

  settings: {
    intro: "Texts of the customer chat page and facts about the store that the bot is given.",
    groups: {
      ui: "Chat page texts",
      store: "Store facts",
    },
    groupHelp: {
      ui: "Shown to customers on the chat page.",
      store: "Given to the bot in its instructions for every question. One line each: line breaks are refused.",
    },
    labels: {
      bot_name: "Bot name",
      welcome_message: "Welcome message",
      handoff_notice: "Handoff notice",
      error_message: "Error message",
      store_name: "Store name",
      store_about: "About the store",
      support_hours: "Support hours",
      support_email: "Support email",
    },
    help: {
      bot_name: "Chat page: the name in the header.",
      welcome_message: "Chat page: the first message a customer sees.",
      handoff_notice: "Chat page: the bot's reply when it cannot answer and hands the question over.",
      error_message:
        "Chat page: the bot's reply when something goes wrong on the server, also shown when the page cannot reach the server.",
      store_name: "Bot instructions: the store's name.",
      store_about: "Bot instructions: what the store is and what it sells.",
      support_hours: "Bot instructions: when the support team can be reached.",
      support_email: "Bot instructions: the address the bot gives to customers.",
    },
    rules: {
      single_line: "One line only",
      email: "An email address",
    },
    // why the server refused one setting, by its reason code
    reasons: {
      unknown_key: "This setting does not exist.",
      wrong_type: "This value must be text.",
      empty: "This must not be empty.",
      too_long: "This is longer than the limit.",
      control_characters: "This contains characters that are not allowed.",
      single_line: "This must be one line, without line breaks.",
      invalid_email: "This is not a valid email address, for example support@example.com.",
    },
    reasonUnknown: "This value was refused.",
    counter: (n, max) => `${n} / ${max}`,
    overLimit: "over the limit",
    nearLimit: "near the limit",
    lastChanged: (date) => `Last changed ${date}`,
    previewTitle: "Preview (not saved yet)",
    previewHelp: "The chat page with the texts in the form. It changes as you type.",
    previewHandoff: "Handoff reply",
    previewError: "Error reply",
    loading: "Loading the settings…",
    loadError: (reason) => `Could not load the settings: ${reason}`,
    none: "The server returned no settings.",
    save: "Save changes",
    saving: "Saving…",
    discard: "Discard changes",
    changedMark: "Changed",
    unchanged: "No changes to save.",
    changedCount: (n) => (n === 1 ? "1 setting changed, not saved yet." : `${n} settings changed, not saved yet.`),
    saved: (labels) => `Saved: ${labels.join(", ")}.`,
    refused: (reason) =>
      `Nothing was saved: the server accepts all the changes together or none of them. ${reason}`,
    saveNetwork: (reason) => `Could not save: ${reason} Your changes are still in the form.`,
    leaveTitle: "Leave without saving?",
    leaveText: (n) =>
      n === 1 ? "Your change to 1 setting will be lost." : `Your changes to ${n} settings will be lost.`,
    leave: "Leave",
    stay: "Stay",
  },

  reports: {
    intro:
      "A weekly report groups the questions the bot could not answer in one week (Monday to Sunday, Casablanca time) into themes.",
    honesty:
      "The AI model only groups the questions into themes. Every number is counted by the server's code.",
    listTitle: "Saved reports",
    colWeek: "Week",
    colThemes: "Themes",
    colInquiries: "Inquiries",
    colCreated: "Created",
    count: (n) => (n === 1 ? "1 report" : `${n} reports`),
    loading: "Loading reports…",
    loadError: (reason) => `Could not load the reports: ${reason}`,
    emptyTitle: "No report yet",
    emptyText:
      "A weekly report shows how busy the chat was and which themes customers asked about that the bot could not answer, so you know which documents to add. Generate the first one with the button above.",
    weekLink: (range) => `Week of ${range}`,

    back: "All reports",
    detailTitle: (range) => `Week of ${range}`,
    detailLoading: "Loading the report…",
    detailError: (reason) => `Could not load the report: ${reason}`,
    weekSpan: (from, to, zone) => `${from} to ${to}, Casablanca time (${zone}).`,
    created: (date) => `Created ${date}.`,
    totalsTitle: "The week in numbers",
    totals: {
      conversations: "Conversations",
      messages: "Messages",
      handoffs: "Handoffs",
      errors: "Errors",
      inquiries: "Inquiries",
      questions: "Questions",
      customers_waiting: "Customers waiting",
    },
    totalsHelp:
      "Conversations: those with at least one message that week. Inquiries: customer questions the bot promised to come back to. Questions: different questions among them. Customers waiting: still waiting when the report was created.",
    chartTitle: "Inquiries per day",
    chartLabel: (total) => `Bar chart of inquiries per day, ${total} in the week.`,
    chartDay: "Day",
    chartValue: "Inquiries",
    chartTip: (day, n) => `${day}: ${n} ${n === 1 ? "inquiry" : "inquiries"}`,
    themesTitle: (n) => `Themes (${n})`,
    noThemes: "No question went unanswered this week, so there are no themes.",
    themeCounts: (q, i, w) =>
      `${q} ${q === 1 ? "question" : "questions"} · ${i} ${i === 1 ? "inquiry" : "inquiries"} · ${w} ${w === 1 ? "customer" : "customers"} waiting`,
    itemInquiries: (n) => (n === 1 ? "1 inquiry" : `${n} inquiries`),

    generateTitle: "Generate a report",
    generateHint:
      "Only finished weeks can be reported, one report per week. Generating calls the AI model once and saves the report.",
    weekLabel: "Week",
    lastWeekOption: (range) => `Last finished week (${range})`,
    weekOption: (range) => range,
    hasReport: "report saved",
    generate: "Generate report",
    confirmTitle: "Generate the report?",
    confirmWeek: (label) => `Week: ${label}.`,
    confirmText:
      "This calls the AI model once to group the week's unanswered questions into themes, then saves a report. Every number is counted by the server's code. It can take a while.",
    confirmGenerate: "Generate",
    working: "Generating the report… the AI model is grouping the questions, this can take a while.",
    workingShort: "Generating…",
    generated: (range) => `Report saved for the week of ${range}.`,
    openReport: "Open the report",
    exists: (reason) => `${reason}.`,
    replace: "Replace it",
    replaceTitle: "Replace the saved report?",
    replaceText:
      "The report already saved for this week will be overwritten by a new one. This calls the AI model again and can take a while.",
    confirmReplace: "Replace",
    failed: (reason) => `The report was not generated: ${reason}`,
    nothingSaved: "Nothing was saved.",
  },

  home: {
    greeting: { morning: "Good morning", afternoon: "Good afternoon", evening: "Good evening" },
    bannerText: "Here is how the MoroccoTech support chat is doing.",
    bannerDay: (day) => `Today is ${day} in Casablanca.`,
    bannerWaiting: (n) =>
      n === 0
        ? "No inquiry is waiting for an answer."
        : n === 1
          ? "1 inquiry is waiting for an answer."
          : `${n} inquiries are waiting for an answer.`,
    statsLabel: "Today's numbers",
    stats: {
      conversations_today: "Conversations today",
      handoffs_today: "Handoffs today",
      inquiries_today: "Follow-up promises today",
      waiting_inquiries: "Waiting inquiries",
      documents: "Documents",
    },
    statHints: {
      conversations_today: "with at least one message today",
      handoffs_today: "bot replies that handed over",
      inquiries_today: "bot replies promising to come back",
      waiting_inquiries: "all days: one per customer and question",
      documents: "in the knowledge base",
    },
    statsNote: (zone) =>
      `"Today" is the calendar day in Casablanca (${zone}), from midnight to midnight. Waiting inquiries and documents are totals, not only today's.`,
    statsLoading: "Loading today's numbers…",
    statsError: (reason) => `Could not load today's numbers: ${reason}`,

    quickTitle: "Quick actions",
    quickUpload: "Upload a document",
    quickInquiries: "Open inquiries",
    quickSettings: "Open settings",

    attentionTitle: "Needs attention",
    attentionLoading: "Loading waiting questions…",
    attentionError: (reason) => `Could not load the waiting questions: ${reason}`,
    attentionEmpty: "Nothing is waiting. Every customer question has been answered or handled.",
    waitingBadge: (n) => `${n} waiting`,
    attentionAll: "All waiting questions",
    attentionMore: (n) => `All waiting questions (${n} more)`,

    reportTitle: "Latest report",
    reportLoading: "Loading the latest report…",
    reportError: (reason) => `Could not load the latest report: ${reason}`,
    reportWeek: (range) => `Week of ${range}`,
    reportSummary: (inquiries, themes) =>
      `${inquiries} ${inquiries === 1 ? "inquiry" : "inquiries"} in ${themes} ${themes === 1 ? "theme" : "themes"}.`,
    reportTopThemes: "Top themes",
    reportNoThemes: "No question went unanswered that week.",
    reportOpen: "Open the report",
    reportEmpty: "No report yet. A weekly report groups the questions the bot could not answer into themes.",
    reportGenerate: "Generate one in Reports",
    themeInquiries: (n) => (n === 1 ? "1 inquiry" : `${n} inquiries`),
  },

  // api.js errors that do not come with the server's own text
  errors: {
    network: "the server could not be reached. Is the API running on 127.0.0.1:8000?",
    http: (status) => `the server answered HTTP ${status}`,
    unexpected: "the server sent an unexpected response",
  },
};

export default STRINGS;
