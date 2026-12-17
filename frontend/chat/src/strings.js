// Every text the customer can see lives here, so the page can be translated
// later by swapping this one object. `dir` will become "rtl" for Arabic.
// botName, greeting and errorText are only fallbacks: the page shows the texts
// from GET /settings when they arrive (see useSettings.js).
const STRINGS = {
  botName: "Zelli",
  locale: "en",
  dir: "ltr",

  title: "PolyChat AI",
  greeting: "How can I help with your order or a product?",
  newChat: "New chat",
  closeChat: "Close chat",
  you: "You",
  typing: "Typing",

  inputPlaceholder: "Write your message…",
  inputLabel: "Your message",
  send: "Send",
  counter: (n, max) => `${n} / ${max}`,

  errorText: "Sorry, I couldn't reach our server. Please check your connection and try again.",
  tooFastText: "You are sending messages very quickly. Please wait a minute, then try again.",
  retry: "Retry",

  // The server sends its own handoff and error replies (editable in the admin
  // settings); these are only the page's fallbacks when GET /settings fails.
  handoffNotice: "Sorry, I can't help with that here. I've passed your conversation to our support team.",

  // 👍 / 👎 under each bot reply
  rateLabel: "Was this answer helpful?",
  rateUp: "Helpful",
  rateDown: "Not helpful",
  rateFailed: "Your rating was not saved. Please try again.",

  supportTeam: "Support team",
  waitingTitle: "Waiting for the support team",
  waitingNotice:
    "Thanks, your conversation has been passed to our support team. They reply here when they are available, during support hours. You can also start a new chat at any time.",
  humanTitle: "A team member is replying",

  botTagline: "MoroccoTech assistant",

  quickTitle: "Quick questions",
  quickQuestions: [
    "Is the Mechanical Keyboard K2 in stock?",
    "How long does delivery to Tangier take?",
    "Can I pay in installments?",
    "What is your return policy?",
  ],

  // Copied from data/knowledge_base (shipping-fees, shipping-delivery, returns, payments).
  // Keep them in sync: strings.test.js checks every number against the documents.
  factsTitle: "Store information",
  facts: [
    { value: "600 MAD", label: "Free delivery from" },
    { value: "1 business day", label: "Delivery in Casablanca" },
    { value: "15 days", label: "To return an unused product" },
    { value: "Cash or card", label: "Cash on delivery all over Morocco, or pay by card" },
  ],
};

export default STRINGS;
