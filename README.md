# MoroccoTech support bot

![CI](https://github.com/mamineboukal-cyber/AI_Customer_Support/actions/workflows/ci.yml/badge.svg)

RAG customer-support bot for MoroccoTech (Postgres + pgvector retrieval, Gemini generation).

## Settings

One `settings` table (migration 0008) holds two kinds of values. Uploading or deleting
documents never touches it.

| key | kind | max length | used for |
| --- | --- | --- | --- |
| `bot_name` | ui | 40 | chat page |
| `welcome_message` | ui | 300 | chat page |
| `handoff_notice` | ui | 300 | the bot's reply when it cannot help (handoff) |
| `error_message` | ui | 300 | the bot's reply when something fails (error) |
| `store_name` | store | 60 | the bot's instructions |
| `store_about` | store | 600 | the bot's instructions |
| `support_hours` | store | 120 | the bot's instructions |
| `support_email` | store | 120 | the bot's instructions (must look like an email) |

- `GET /settings` (public, no `/admin`): the `ui` texts only, as one JSON object. Store
  facts are never sent there.
- The `store` facts are read on every question and added to the bot's instructions in
  a block marked as data, with the rule that when they disagree with the documents, the
  store information wins. Store values are one line each (no line breaks or control
  characters), and they are written into the block as JSON strings with `<` and `>`
  escaped, so a value cannot end the block or pose as a new instruction. If the table
  cannot be read, the bot answers with the defaults from `app/settings.py`.

After pulling this change, run `alembic upgrade head` to create and seed the table.

`handoff_notice` and `error_message` are read each time the bot gives such a reply, so
an edit applies to the next one; if the table cannot be read, the defaults from
`app/settings.py` are used. Messages already stored keep the text they were sent with.
Whether a reply is a handoff or an error is decided where the reply is made (the
`reply_kind` stored with it, and the `handoff` flag of `/chat`), never by comparing
its text.

## Customer chat routes

- `POST /chat` with `{"message": "...", "session_id": ..., "visitor_id": ...}`: one turn
  of the conversation. The response has `reply`, `session_id`, `visitor_id`,
  `reply_kind` (`normal`, `inquiry`, `handoff` or `error`), `handoff` and `inquiry`,
  and `user_message_id` / `reply_message_id`: the ids of the two messages it stored
  (the page polls the endpoint below with `after=reply_message_id`).
- `GET /chat/{session_id}/messages?visitor_id=<uuid>&after=<message id>`: the
  conversation's messages with an id greater than `after` (default 0: all), oldest
  first, each with `id`, `role` (`user` or `assistant`), `text`, `created_at` and
  `reply_kind`. At most 100 per call: `has_more` says whether more are waiting, and
  `next_after` is the `after` to send next. This is how the chat page sees an answer an
  admin sent later. Only the conversation's own visitor can read it: an unknown
  session, a wrong or missing visitor, a conversation without a visitor or a malformed
  id all give the same `404 {"detail": "conversation not found"}`. Read-only.

## Customer chat page (`frontend/`)

A React page (Vite). `cd frontend && npm ci`, then `npm run dev` (port 5173; `/chat`
and `/settings` are forwarded to the API on port 8000), `npm test` and `npm run build`.

- On load it reads `GET /settings` and shows `bot_name` in the header and
  `welcome_message` in the first bubble. The texts in `src/strings.js` are shown
  first and kept if the request fails or takes more than 4 seconds: the page never
  waits for it.
- A handoff or error reply is the server's own text (the editable settings), shown
  once, in a bubble of its own colour; nothing is added under it. When the server
  cannot be reached, the page shows the `error_message` text with a Retry button.
- While a conversation exists and the tab is visible, the page asks
  `GET /chat/{session_id}/messages` for new messages about every 10 seconds (after
  an error the wait doubles, up to 2 minutes), so an admin's later answer appears
  in the chat. It pauses while the tab is hidden, stops on "New chat", never shows
  a message twice, and remembers where it was (the last message id) across reloads.
  A 404 stops it until the customer's next message.

## Admin routes (`/admin/...`): no authentication yet

The admin routes have **no login yet**:

- `POST /admin/upload`: one PDF of up to 10 MB, saved in `data/inbox`, ingested, then
  moved to `data/processed`.
- `GET /admin/stats`: numbers for the dashboard home page (waiting inquiries, and
  today's conversations, handoffs and inquiries, "today" being the Africa/Casablanca
  day), plus the number of documents.
- `GET /admin/documents`: the knowledge-base documents with their chunk counts, most
  recently added or updated first.
- `DELETE /admin/documents/{id}`: deletes a document and its chunks (204, or 404).
  The file in `data/processed` is kept.
- `GET /admin/inquiries?status=waiting|all`: the questions the bot could not answer,
  most waiting customers first.
- `GET /admin/inquiries/{id}`: one question with every conversation that asked it,
  and whether the answer was delivered (or why not). Each conversation shows the
  customer message that raised the inquiry (marked `"triggered_inquiry": true`) with up
  to 3 messages before and 3 after it, oldest first.
- `POST /admin/inquiries/{id}/answer` with `{"text": "..."}`: answers everyone waiting,
  exactly like `python -m app.admin answer`. One Gemini call per waiting conversation,
  one after another, inside the request.
- `PATCH /admin/inquiries/{id}` with `{"status": "ignored"}` or `{"status": "pending"}`:
  ignore a question (new customers asking it get the handoff notice instead of being
  promised an answer) or bring it back.
- `POST /admin/inquiries/{id}/requeue`: puts the answers that could not be delivered
  back to waiting, to answer them again. Delivered answers are never sent twice.
- `GET /admin/visitors?limit=20&offset=0`: one entry per visitor (an anonymous browser)
  with its number of conversations and messages, first and last activity, and how many
  of the bot's replies were handoffs and inquiries. Most recently active first;
  `limit` is 1 to 100; the answer includes the `total`. Conversations that have no
  visitor (from before visitors existed) are one entry whose `id` is `null`.
- `GET /admin/visitors/{visitor_id}/conversations`: that visitor's conversations, newest
  first, each with its session id, message count, first and last message time, a
  100-character preview of the first customer message, and its handoff and inquiry
  counts. Use the word `null` for the conversations without a visitor. 404 for an
  unknown visitor.
- `GET /admin/conversations/{id}`: the whole conversation in order (each message with
  its id, role, text, time and reply kind) and the inquiries raised in it (inquiry id,
  ledger id, topic, status). 404 if unknown.
- `GET /admin/settings`: every setting with its value, kind (`ui` or `store`) and
  `updated_at`.
- `PATCH /admin/settings` with `{"key": "new value", ...}`: changes several settings at
  once, all or nothing. Values are trimmed and must not be empty; an unknown key, an
  empty or too long value is refused with 422 and nothing is saved. The keys are fixed
  in `app/settings.py`: they can be edited, never added or deleted.

Anyone who can reach the server can read these numbers and conversations, add or
delete documents in the bot's knowledge base, and send answers to customers. Until
authentication exists, run the API on the loopback address only:

```
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Do not use `--host 0.0.0.0` or put this app behind a public proxy. If the admin
interface is later served from a different domain, the API will also need a CORS
configuration that allows only that origin.
