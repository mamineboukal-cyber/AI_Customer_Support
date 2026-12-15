import { useEffect, useRef, useState } from "react";
import { fetchNewMessages, rateMessage, sendMessage } from "./api";
import { clearChat, loadChat, loadVisitorId, saveChat, saveVisitorId } from "./storage";

// New messages (for example an admin's later answer) are fetched every POLL_MS while
// a conversation exists and the page is visible; after an error the wait doubles up
// to MAX_BACKOFF_MS, and goes back to POLL_MS after the next success.
export const POLL_MS = 10_000;
// While the conversation waits for the team or a team member replies, look sooner.
export const POLL_FAST_MS = 3_000;
export const MAX_BACKOFF_MS = 120_000;

// Not crypto.randomUUID(): browsers only offer it on https or localhost,
// and the page may be opened from a phone on the local network over http.
let counter = 0;
function newId() {
  counter += 1;
  return `${Date.now()}-${counter}`;
}

function makeMessage(role, text, extra = {}) {
  return { id: newId(), role, text, time: new Date().toISOString(), ...extra };
}

// The first bubble: its text follows the welcome setting (see Message.jsx).
function freshChat() {
  return { sessionId: null, cursor: null, messages: [makeMessage("bot", "", { greeting: true })] };
}

// The saved chat, or a new one. The old "no live agent" cards are dropped: the
// server's reply already says it could not answer. If the page was closed while
// waiting (the last item is the customer's question), add an error item so they
// can press Retry.
function restoreChat() {
  const saved = loadChat();
  if (!saved) return freshChat();
  const messages = saved.messages.filter((message) => message.role !== "handoff");
  if (messages.length === 0) return freshChat();
  const last = messages[messages.length - 1];
  // a user message with a serverId reached the server: nothing to retry
  if (last.role !== "user" || last.serverId) return { ...saved, messages };
  return { ...saved, messages: [...messages, makeMessage("error", "", { retryText: last.text })] };
}

function highest(...ids) {
  const known = ids.filter((id) => Number.isSafeInteger(id));
  return known.length ? Math.max(...known) : null;
}

// All the chat logic in one place; the components only display what it returns.
// - messages: everything shown in the chat (user, bot and error items); a bot item
//   carries the server's reply kind ("handoff", "error", ...) in `kind`
// - waiting: true while a reply is on its way
// - send(text), retry(errorId), newChat(), rate(messageId, "up" | "down")
export default function useChat() {
  const [chat, setChat] = useState(restoreChat);
  const [waiting, setWaiting] = useState(false);
  // Goes up after every answered message: restarts the polling loop (for example
  // after a 404 stopped it), with its timer counted from the latest reply.
  const [pollRound, setPollRound] = useState(0);
  // Refs change immediately (state only changes on the next render), so they
  // can stop a second send in the same moment and spot replies from an old chat.
  const busy = useRef(false);
  const generation = useRef(0);
  // The visitor id from the server, kept in memory too: without storage the page
  // still sends the same id for as long as it stays open. Not part of the chat,
  // so "New chat" keeps it.
  const visitorId = useRef(undefined);
  if (visitorId.current === undefined) visitorId.current = loadVisitorId();
  // The latest chat, for the polling loop (which outlives a single render).
  // Who answers: "bot" | "waiting_human" | "human", from the latest response (POST
  // /chat or a poll). The ref is for the polling loop; "New chat" resets both.
  const [mode, setModeState] = useState("bot");
  const modeRef = useRef("bot");
  function setMode(next) {
    modeRef.current = next;
    setModeState(next);
  }
  const chatRef = useRef(chat);
  chatRef.current = chat;
  // The latest rating request of each message: an older answer never overwrites a newer click.
  const ratingRounds = useRef(new Map());

  useEffect(() => {
    saveChat(chat);
  }, [chat]);

  function addMessages(...items) {
    setChat((current) => ({ ...current, messages: [...current.messages, ...items] }));
  }

  async function ask(text) {
    busy.current = true;
    setWaiting(true);
    const myGeneration = generation.current;
    try {
      const result = await sendMessage(text, chat.sessionId, visitorId.current);
      // Before the "New chat" check: the visitor id stays valid across chats.
      if (result.visitorId && result.visitorId !== visitorId.current) {
        visitorId.current = result.visitorId;
        saveVisitorId(result.visitorId);
      }
      if (myGeneration !== generation.current) return; // "New chat" was pressed meanwhile
      // Always keep the id from the LAST response: the server replaces ids it does not know.
      setMode(result.mode);
      setChat((current) => {
        const sameConversation = current.sessionId === result.sessionId;
        const shown = current.messages.some(
          (m) => result.replyMessageId !== null && m.serverId === result.replyMessageId,
        );
        const reply = makeMessage("bot", result.reply, {
          kind: result.replyKind,
          ...(result.replyMessageId !== null ? { serverId: result.replyMessageId } : {}),
        });
        // the customer's message reached the server: keep its id (see restoreChat)
        let stored = current.messages;
        if (result.userMessageId !== null) {
          const at = stored.findLastIndex((m) => m.role === "user" && !m.serverId);
          if (at >= 0) stored = stored.map((m, i) => (i === at ? { ...m, serverId: result.userMessageId } : m));
        }
        return {
          sessionId: result.sessionId,
          // a new conversation (the server replaced the session) starts a new cursor
          cursor: highest(sameConversation ? current.cursor : null, result.replyMessageId),
          // the polling loop may have shown this reply already: never twice
          // a silent turn adds no bubble: the banner carries that notice
          messages: shown || result.botSilent ? stored : [...stored, reply],
        };
      });
      setPollRound((n) => n + 1);
    } catch (error) {
      if (myGeneration !== generation.current) return;
      // 429: the server's rate limit; the message can be sent again a little later
      const tooFast = error?.status === 429;
      addMessages(makeMessage("error", "", { retryText: text, tooFast }));
    } finally {
      if (myGeneration === generation.current) {
        busy.current = false;
        setWaiting(false);
      }
    }
  }

  // Polling for messages that came later. Runs while there is a conversation;
  // stops on "New chat" (sessionId becomes null) and when the page unmounts.
  useEffect(() => {
    const sessionId = chat.sessionId;
    if (!sessionId) return undefined;
    const myGeneration = generation.current;
    let stopped = false;
    let timer = null;
    let inFlight = false;
    let failures = 0;
    // The highest id this loop has seen. The cursor in state only reaches chatRef
    // on the next render; the next request must not wait for that.
    let seen = null;
    // A chat saved before message ids existed has no cursor: the first round only
    // learns where the conversation is (nothing is added), so old replies are
    // never shown a second time.
    let catchingUp = chatRef.current.cursor === null;

    const hidden = () => typeof document !== "undefined" && document.visibilityState === "hidden";
    const isCurrent = () =>
      !stopped && myGeneration === generation.current && chatRef.current.sessionId === sessionId;

    const pollWait = () => (modeRef.current === "bot" ? POLL_MS : POLL_FAST_MS);

    function schedule(ms) {
      clearTimeout(timer);
      timer = setTimeout(tick, ms);
    }

    async function tick() {
      if (!isCurrent()) return;
      if (hidden()) return; // resumed by the visibilitychange listener
      // No visitor id, or a reply on its way (its result brings the new ids): try later.
      if (!visitorId.current || busy.current) {
        schedule(pollWait());
        return;
      }
      inFlight = true;
      try {
        const after = highest(chatRef.current.cursor, seen) ?? 0;
        const result = await fetchNewMessages(sessionId, visitorId.current, after);
        if (!isCurrent()) return;
        failures = 0;
        setMode(result.mode);
        seen = highest(seen, after || null, ...result.messages.map((m) => m.id));
        const wasCatchingUp = catchingUp;
        if (!result.hasMore) catchingUp = false;
        setChat((current) => {
          if (current.sessionId !== sessionId) return current;
          const cursor = highest(current.cursor, ...result.messages.map((m) => m.id));
          if (wasCatchingUp) return { ...current, cursor };
          const shown = new Set(current.messages.map((m) => m.serverId).filter(Boolean));
          const fresh = result.messages.filter(
            (m) => m.role === "assistant" && m.id > (current.cursor ?? 0) && !shown.has(m.id),
          );
          return {
            ...current,
            cursor,
            messages: [
              ...current.messages,
              ...fresh.map((m) => makeMessage("bot", m.text, { kind: m.replyKind, serverId: m.id, ...(m.byAdmin ? { byAdmin: true } : {}) })),
            ],
          };
        });
        schedule(result.hasMore ? 0 : pollWait());
      } catch (error) {
        if (!isCurrent()) return;
        // 404: the server does not show this conversation to this visitor; asking
        // again would only repeat it. Polling starts again with the next message.
        if (error?.status === 404) return;
        failures += 1;
        schedule(Math.min(POLL_MS * 2 ** failures, MAX_BACKOFF_MS));
      } finally {
        inFlight = false;
      }
    }

    function onVisibilityChange() {
      if (hidden()) {
        clearTimeout(timer);
      } else if (!inFlight) {
        schedule(0); // back on the page: look for news at once
      }
    }

    document.addEventListener("visibilitychange", onVisibilityChange);
    if (!hidden()) schedule(pollWait());
    return () => {
      stopped = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
    // a new session (first reply, or the server replaced it) or a new reply restarts the loop
  }, [chat.sessionId, pollRound]);

  function send(text) {
    if (busy.current) return;
    addMessages(makeMessage("user", text));
    ask(text);
  }

  function retry(errorId) {
    const failed = chat.messages.find((message) => message.id === errorId);
    if (busy.current || !failed) return;
    setChat((current) => ({
      ...current,
      messages: current.messages.filter((message) => message.id !== errorId),
    }));
    ask(failed.retryText);
  }

  function updateMessage(id, fields) {
    setChat((current) => ({
      ...current,
      messages: current.messages.map((m) => (m.id === id ? { ...m, ...fields } : m)),
    }));
  }

  // 👍 or 👎 on a bot reply the server stored; the same button again takes it back.
  // Shown at once; if the server refuses, the previous rating comes back with a notice.
  async function rate(id, rating) {
    const { sessionId, messages } = chatRef.current;
    const message = messages.find((m) => m.id === id);
    if (!message?.serverId || !sessionId || !visitorId.current) return;
    const previous = message.rating ?? null;
    const next = previous === rating ? null : rating;
    const round = (ratingRounds.current.get(id) ?? 0) + 1;
    ratingRounds.current.set(id, round);
    const myGeneration = generation.current;
    const isLatest = () => myGeneration === generation.current && ratingRounds.current.get(id) === round;
    updateMessage(id, { rating: next, ratingFailed: false });
    try {
      const saved = await rateMessage(sessionId, visitorId.current, message.serverId, next);
      if (isLatest()) updateMessage(id, { rating: saved });
    } catch {
      if (isLatest()) updateMessage(id, { rating: previous, ratingFailed: true });
    }
  }

  function newChat() {
    generation.current += 1;
    busy.current = false;
    setWaiting(false);
    clearChat();
    setMode("bot");
    setChat(freshChat());
  }

  return { messages: chat.messages, mode, waiting, send, retry, newChat, rate };
}
