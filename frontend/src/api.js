// Talks to the FastAPI backend:
// - POST /chat {message, session_id?, visitor_id?}
// - GET /settings (the editable texts of this page)
// - GET /chat/{session_id}/messages?visitor_id=&after= (messages that came later,
//   for example an admin's answer)
// - PUT /chat/{session_id}/messages/{id}/rating {visitor_id, rating} (👍 or 👎 on a reply)
// Any failure (network, HTTP error, unexpected body) becomes one ChatError,
// so the page only has to handle one kind of problem.
import { isVisitorId } from "./storage";

export class ChatError extends Error {
  constructor(message, status = null) {
    super(message);
    this.status = status; // the HTTP status when the server answered, else null
  }
}

const MODES = ["bot", "waiting_human", "human"];
const REPLY_KINDS = ["normal", "inquiry", "handoff", "error"];
const RATINGS = ["up", "down"];

function ratingOf(value) {
  return RATINGS.includes(value) ? value : null;
}

// A message id from the server: a positive whole number, else null.
// A missing or unknown mode (an older server) means the bot answers.
function modeOf(value) {
  return MODES.includes(value) ? value : "bot";
}

function messageId(value) {
  return Number.isSafeInteger(value) && value > 0 ? value : null;
}

async function getJson(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch (error) {
    throw new ChatError(error.message);
  }
  if (!response.ok) throw new ChatError(`HTTP ${response.status}`, response.status);
  try {
    return await response.json();
  } catch {
    throw new ChatError("Unexpected response");
  }
}

export async function sendMessage(message, sessionId, visitorId = null) {
  const body = { message };
  if (sessionId) body.session_id = sessionId;
  if (visitorId) body.visitor_id = visitorId;
  const data = await getJson("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (typeof data?.reply !== "string" || typeof data?.session_id !== "string") {
    throw new ChatError("Unexpected response");
  }
  const handoff = data.handoff === true;
  return {
    reply: data.reply,
    sessionId: data.session_id,
    handoff,
    // an older server sends no reply_kind: the handoff flag still tells a handoff
    replyKind: REPLY_KINDS.includes(data.reply_kind) ? data.reply_kind : handoff ? "handoff" : "normal",
    // null when missing or malformed: the page then keeps the id it already has
    visitorId: isVisitorId(data.visitor_id) ? data.visitor_id : null,
    // ids of the two stored messages; null from an older server
    userMessageId: messageId(data.user_message_id),
    replyMessageId: messageId(data.reply_message_id),
    mode: modeOf(data.mode),
    // true: the bot stayed silent and `reply` is only the waiting notice
    botSilent: data.bot_silent === true,
  };
}

// The texts the admin can edit. Only non-empty strings are kept: anything
// else falls back to the page's own text. Gives up after `timeoutMs`.
const SETTING_KEYS = {
  bot_name: "botName",
  welcome_message: "welcome",
  handoff_notice: "handoffNotice",
  error_message: "errorText",
  waiting_human_notice: "waitingNotice",
};

export async function fetchSettings(timeoutMs = 4000) {
  const controller = typeof AbortController === "function" ? new AbortController() : null;
  const timer = controller ? setTimeout(() => controller.abort(), timeoutMs) : null;
  try {
    const data = await getJson("/settings", controller ? { signal: controller.signal } : undefined);
    const texts = {};
    for (const [key, name] of Object.entries(SETTING_KEYS)) {
      if (typeof data?.[key] === "string" && data[key].trim()) texts[name] = data[key];
    }
    return texts;
  } finally {
    if (timer) clearTimeout(timer);
  }
}

// Messages of this conversation with an id greater than `after`, oldest first.
// Items that are not well formed are skipped.
export async function fetchNewMessages(sessionId, visitorId, after) {
  const query = new URLSearchParams({ visitor_id: visitorId, after: String(after) });
  const data = await getJson(`/chat/${encodeURIComponent(sessionId)}/messages?${query}`);
  if (!Array.isArray(data?.messages)) throw new ChatError("Unexpected response");
  const messages = data.messages
    .filter(
      (m) =>
        messageId(m?.id) !== null &&
        (m.role === "user" || m.role === "assistant") &&
        typeof m.text === "string",
    )
    .map((m) => ({
      id: m.id,
      role: m.role,
      text: m.text,
      replyKind: REPLY_KINDS.includes(m.reply_kind) ? m.reply_kind : "normal",
      byAdmin: m.by_admin === true,
      rating: ratingOf(m.rating),
    }));
  return { messages, hasMore: data.has_more === true, mode: modeOf(data.mode) };
}

// The customer's rating of a bot reply: "up", "down", or null to take it back.
// Resolves to the rating the server stored.
export async function rateMessage(sessionId, visitorId, messageId, rating) {
  const data = await getJson(
    `/chat/${encodeURIComponent(sessionId)}/messages/${encodeURIComponent(messageId)}/rating`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ visitor_id: visitorId, rating }),
    },
  );
  if (data?.rating !== null && !RATINGS.includes(data?.rating)) throw new ChatError("Unexpected response");
  return data.rating;
}
