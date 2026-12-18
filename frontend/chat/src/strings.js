// Every text the customer can see lives here, so the page can be translated
// later by swapping this one object. `dir` will become "rtl" for Arabic.
// botName, greeting and errorText are only fallbacks: the page shows the texts
// from GET /settings when they arrive (see useSettings.js).
const STRINGS = {
  botName: "Zelli",
  locale: "en",
  dir: "ltr",

  title: "PolyChat AI",
  greeting: "How can I help today?",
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

  botTagline: "MoroccoTech AI assistant",
  welcomeTitle: "Welcome to MoroccoTech",
  intro: "Ask me about a product, delivery or returns.",
  languages: "English, Français, العربية or Darija.",
  online: "Online",
  sent: "Sent",
  topics: [
    {
      label: "Delivery",
      question: "How fast is delivery in Casablanca?",
      color: "#6934ce",
      path: "M2 6h12v11H8m-4 0H2V6m12 4h4l4 4v3h-2m-4 0h-2 M8 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0m12 0a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
    },
    {
      label: "Product stock",
      question: "Is the Mechanical Keyboard K2 in stock?",
      color: "#117866",
      path: "M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5M12 12v10M7 5l9 5",
    },
    {
      label: "Returns",
      question: "What is your return policy?",
      color: "#bd530f",
      path: "M3 10a9 9 0 1 1 2 8M3 4v6h6",
    },
    {
      label: "Payment",
      question: "Can I pay on delivery?",
      color: "#6934ce",
      path: "M2 5h20v14H2zM2 10h20M6 15h4",
    },
  ],
};

export default STRINGS;
