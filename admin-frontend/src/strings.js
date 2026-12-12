// Every text the admin can see lives here, so the dashboard can be translated
// later (Arabic) by swapping this one object. `dir` will become "rtl" for Arabic.

// The API's port in development, set by vite.config.js from API_PORT (8000 by default).
const API_PORT = typeof __API_PORT__ === "undefined" ? "8000" : __API_PORT__;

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
    gaps: "Knowledge gaps",
    conversations: "Conversations",
    documents: "Documents",
    settings: "Settings",
    reports: "Reports",
  },
  collapse: "Collapse",
  expand: "Expand sidebar",

  // The signed-in admin, top right.
  topbar: {
    initial: "A",
    accountLabel: "Signed-in admin",
    menu: "Open menu",
    signOut: "Sign out",
  },

  login: {
    title: "Sign in",
    intro: "Sign in with the admin name and password set in the server's .env file.",
    username: "Name",
    password: "Password",
    submit: "Sign in",
    submitting: "Signing in…",
    wrong: "Wrong name or password.",
    expired: "Your session has ended: sign in again.",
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
    // the customer's thumbs up or down on a bot reply
    ratings: { up: "👍 Liked", down: "👎 Disliked" },
    ratingTitles: { up: "The customer rated this reply useful.", down: "The customer rated this reply not useful." },
    // what the bot was given before the reply: knowledge base passages and products
    sources: (n) => (n === 1 ? "1 source" : `${n} sources`),
    sourcesLabel: "What the bot found before replying",
    sourceKinds: { document: "Document", saved_answer: "Saved answer", product: "Product" },
    similarity: (value) => `Similarity ${value}`,
    score: (value) => `Rank score ${value}`,
    searchedFor: (query) => `Searched for: ${query}`,
    sourcesNote:
      "Similarity shows how close a passage's meaning is to the search, from 0 to 1. The rank score mixes the meaning search and the keyword search to order the passages; it is not a percentage.",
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
    // Inquiries count CONVERSATIONS: one inquiry per conversation and question, so a
    // customer who asks again in the same conversation is not counted again. The
    // Knowledge gaps page counts customer MESSAGES instead (see gaps.asked).
    colWaiting: "Conversations waiting",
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
    waitingCount: (n) => (n === 0 ? "No conversation waiting" : n === 1 ? "1 conversation waiting" : `${n} conversations waiting`),
    // an ignored question needs no attention: its customers are not counted as waiting
    // on Home or in the waiting list (set it back to pending to answer them)
    waitingIgnored: (n) =>
      `${n === 1 ? "1 customer was" : `${n} customers were`} waiting when it was ignored: not counted as waiting. Set it back to pending to answer them.`,
    askedIn: (n, listed) => `Asked in ${n} ${n === 1 ? "conversation" : "conversations"} (${listed} listed below)`,
    reviewedOn: (date) => `Reviewed or ignored ${date}`,
    factApproved: "Approved answer",
    approvedHelp: "Saved to the knowledge base: the bot uses it for later customers.",
    noApproved: "None yet",

    customersTitle: (n) => `Conversations that asked (${n})`,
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
    intro: "Every conversation with the bot, grouped by visitor (one browser).",
    filterLabel: "Show",
    filterAll: "All visitors",
    modes: { waiting_human: "Waiting for a human", human: "A team member is replying", bot: "Bot" },
    modeBadges: { waiting_human: "Waiting for a human", human: "Team member replying", bot: "Bot" },
    modeLoading: "Loading the conversations…",
    modeError: (reason) => `Could not load the conversations: ${reason}`,
    noModeConversations: "No conversation in this mode.",
    colLastMessageAt: "Last message",
    waitingBadge: (n) => `${n} waiting for a human`,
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

    mode: "Mode",
    replyTitle: "Reply to the customer",
    replyLabel: "Your message",
    replyHint: "The customer sees it as a message from the support team. The bot stays silent until you return the conversation to it, or after 30 minutes without a team message.",
    replyCounter: (n, max) => `${n} / ${max}`,
    replyOver: "over the limit",
    send: "Send",
    sending: "Sending…",
    sendError: (reason) => reason,
    sent: "Message sent. The customer now sees a team member replying.",
    returnToBot: "Return to bot",
    returnTitle: "Return this conversation to the bot?",
    returnBody: "The bot will answer the customer's next message.",
    returning: "Returning…",
    returnDone: (changed, previous) =>
      changed
        ? `Returned to the bot (it was: ${STRINGS.conversations.modes[previous] ?? previous}). It will answer the customer's next message.`
        : "Nothing changed: the conversation was already with the bot.",
    returnError: (reason) => `Not returned: ${reason}`,
    markAnswered: "Mark as answered",
    marking: "Marking…",
    markHelp: "You answered this question in the chat: your latest message here becomes its answer, and the customer no longer counts as waiting.",
    markNeedsReply: "Reply to the customer first, then mark it answered.",
    markDone: (topic) => `Marked as answered: "${topic}". Your latest message is recorded as its answer.`,
    markError: (reason) => `Not marked: ${reason}`,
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
      waiting_human_notice: "Waiting notice",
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
      waiting_human_notice: "Chat page: shown while a customer waits for the support team.",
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
      "Every Monday the dashboard makes a summary of the week that just ended (Monday to Sunday, Casablanca time): how it went compared with the week before, and what to add to the knowledge base.",
    honesty: "Every number is counted by the server's code; no AI model writes the report.",
    listTitle: "Weekly reports",
    colWeek: "Week",
    colConversations: "Conversations",
    colHandoffs: "Handoffs",
    colSatisfaction: "Satisfaction",
    colTopGap: "Top gap",
    count: (n) => (n === 1 ? "1 report" : `${n} reports`),
    loading: "Loading reports…",
    loadError: (reason) => `Could not load the reports: ${reason}`,
    emptyTitle: "No report yet",
    emptyText: "The first weekly summary appears here once a full week, Monday to Sunday, has passed.",
    weekLink: (range) => `Week of ${range}`,
    oldFormat: "Opens to update",

    back: "All reports",
    detailTitle: (range) => `Week of ${range}`,
    detailLoading: "Loading the report…",
    detailError: (reason) => `Could not load the report: ${reason}`,
    weekSpan: (from, to, zone) => `${from} to ${to}, Casablanca time (${zone}).`,
    created: (date) => `Made ${date}.`,

    comparisonTitle: "Compared with the week before",
    metrics: { conversations: "Conversations", handoffs: "Handoffs", satisfaction: "Satisfaction" },
    noRatings: "No ratings",
    change: { up: (d) => `Up ${d} from the week before`, down: (d) => `Down ${d} from the week before`, same: "Same as the week before" },
    noComparison: "Nothing to compare with the week before",
    points: (n) => `${n} ${n === 1 ? "point" : "points"}`,
    previous: (value) => `Week before: ${value}`,
    comparisonHelp:
      "Satisfaction: the share of thumbs up among the ratings customers gave the bot's replies that week. Fewer handoffs and a higher satisfaction are good news (green).",

    gapsTitle: "Top knowledge gaps",
    // count: customer messages; c: the distinct conversations they come from
    gapCounts: (n, c) => `${n} customer ${n === 1 ? "message" : "messages"} · ${c} ${c === 1 ? "conversation" : "conversations"}`,
    suggestions: {
      answer_inquiry: "Customers are waiting for an answer: answer the question in Inquiries and save it to the knowledge base, so the bot can answer it next time.",
      fix_document: "Customers rated the bot's answer down: correct or complete the document that covers this topic.",
    },
    openQuestion: "Open the question",
    noGaps: "No knowledge gap this week: the bot answered every question.",
    allGaps: "All knowledge gaps",

    improvedTitle: "What improved",
    improvedSaved: (n) => `Answered and saved to the knowledge base · ${n} customer ${n === 1 ? "message" : "messages"} the week before`,
    improvedQuiet: (n) => `No customer ran into it this week · ${n} customer ${n === 1 ? "message" : "messages"} the week before`,
    noImproved: "None of the week before's gaps has gone away yet.",

    totalsTitle: "More numbers",
    totals: {
      messages: "Messages",
      errors: "Errors",
      inquiries: "Inquiries",
      ratings_up: "Thumbs up",
      ratings_down: "Thumbs down",
    },
    chartTitle: "Inquiries per day",
    chartLabel: (total) => `Bar chart of inquiries per day, ${total} in the week.`,
    chartDay: "Day",
    chartValue: "Inquiries",
    chartTip: (day, n) => `${day}: ${n} ${n === 1 ? "inquiry" : "inquiries"}`,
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
      messages_today: "Messages today",
      errors_today: "Errors today",
      new_waiting_today: "New waiting today",
    },
    statHints: {
      conversations_today: "with at least one message today",
      handoffs_today: "bot replies that handed over",
      inquiries_today: "bot replies promising to come back",
      waiting_inquiries: "all days: one per customer and question",
      documents: "in the knowledge base",
      messages_today: "from customers and the bot, and the team",
      errors_today: "bot replies that failed",
      new_waiting_today: "asked today, still waiting",
    },
    satisfactionTitle: "Customer satisfaction",
    satisfactionHint: (up, down, days) =>
      up + down === 0
        ? `no rating in the last ${days} days`
        : `${up} 👍 and ${down} 👎 in the last ${days} days`,
    statsNote: (zone) =>
      `"Today" is the calendar day in Casablanca (${zone}), from midnight to midnight. Waiting inquiries and documents are totals, not only today's.`,
    statsLoading: "Loading today's numbers…",
    statsError: (reason) => `Could not load today's numbers: ${reason}`,

    waitingTitle: "Waiting for a human",
    waitingHint: "customers waiting for the team",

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
    reportSummary: (conversations, satisfaction) =>
      `${conversations} ${conversations === 1 ? "conversation" : "conversations"} · satisfaction ${satisfaction}.`,
    reportTopGaps: "Top knowledge gaps",
    reportNoGaps: "No knowledge gap that week.",
    reportOpen: "Open the report",
    reportEmpty: "No report yet. The first weekly summary appears once a full week has passed.",
    reportAll: "Go to Reports",
    gapTimes: (n) => `${n} customer ${n === 1 ? "message" : "messages"}`,
  },

  gaps: {
    intro:
      "The questions the bot could not answer well: those it promised to come back to, and replies the customer rated 👎. Questions with the same meaning are grouped, the most frequent first. Add what is missing to the knowledge base in Documents, or answer the inquiry. Conversations the bot handed to the team (complaints, requests for a person) are not gaps: find them in Conversations.",
    listLabel: "Knowledge gaps",
    periodLabel: "Period",
    periods: { 7: "Last 7 days", 30: "Last 30 days", 90: "Last 90 days" },
    count: (groups, total) =>
      `${groups} ${groups === 1 ? "topic" : "topics"}, ${total} ${total === 1 ? "question" : "questions"}`,
    loading: "Loading the knowledge gaps…",
    loadError: (reason) => `Could not load the knowledge gaps: ${reason}`,
    empty: "No gap in this period. The bot answered every question without help.",
    reasons: { inquiry: "Follow-up promised", handoff: "Handed to the team", thumbs_down: "Rated 👎" },
    // count = customer MESSAGES (a customer who asks again counts again); conversations
    // = the distinct conversations they come from. Inquiries counts conversations.
    asked: (n) => `${n} customer ${n === 1 ? "message" : "messages"}`,
    conversations: (n) => (n === 1 ? "from 1 conversation" : `from ${n} conversations`),
    countsLabel: "What these numbers count",
    countsHelp:
      "Customer messages: every message that raised an inquiry or got a 👎, so a customer who asks again counts again. Conversations: how many different conversations they come from. Inquiries counts conversations instead (one per conversation and question), so its numbers can be lower.",
    lastAsked: (date) => `last on ${date}`,
    questions: "Questions",
    openConversation: "Open the conversation",
    openInquiry: "Open the inquiry",
    more: (n) => `${n} older ${n === 1 ? "question" : "questions"} not listed.`,
    exactNote:
      "The meaning model could not be loaded, so only questions written the same way are grouped.",
    truncated: (n) => `Only the newest ${n} questions of the period are counted.`,
  },

  // api.js errors that do not come with the server's own text
  errors: {
    network: `the server could not be reached. Is the API running on 127.0.0.1:${API_PORT}?`,
    http: (status) => `the server answered HTTP ${status}`,
    unexpected: "the server sent an unexpected response",
  },
};

export default STRINGS;
