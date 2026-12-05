# MoroccoTech support bot

![CI](https://github.com/mamineboukal-cyber/AI_Customer_Support/actions/workflows/ci.yml/badge.svg)

RAG customer-support bot for MoroccoTech (Postgres + pgvector retrieval, Gemini generation).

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
  ignore a question (new customers asking it are handed to a human instead of being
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

Anyone who can reach the server can read these numbers and conversations, add or
delete documents in the bot's knowledge base, and send answers to customers. Until
authentication exists, run the API on the loopback address only:

```
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Do not use `--host 0.0.0.0` or put this app behind a public proxy. If the admin
interface is later served from a different domain, the API will also need a CORS
configuration that allows only that origin.
