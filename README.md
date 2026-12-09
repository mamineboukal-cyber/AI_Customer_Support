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
| `handoff_notice` | ui | 300 | chat page (not used yet) |
| `error_message` | ui | 300 | chat page (not used yet) |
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

## Weekly report

Once a week the admin sees which topics customers asked about that the bot could not
answer. A week is Monday 00:00 to the next Monday 00:00 in `Africa/Casablanca` (the
zone of `/admin/stats`); by default the report covers the last full week.

- The week's ledger questions are those with an inquiry raised that week. Only their
  topics and ids are sent to the model, in one call, and it returns themes with the
  ids in each. Code checks the answer: every question ends up in exactly one theme,
  ids the model invented are dropped, forgotten ones go to "Other", theme names are
  trimmed and cut to 60 characters. Any number the model writes is ignored.
- Code counts everything: per theme the questions, the inquiries and the customers
  still waiting (distinct conversations with a waiting inquiry); for the week the
  conversations, messages, handoffs, errors and inquiries, and the inquiries per day.
- A week with no inquiries gives a report without calling the model.
- One report per week (table `reports`, migration 0009).

From the command line: `python -m app.admin report [--week-start YYYY-MM-DD]
[--replace]` (exit code 0 saved, 1 the model's grouping was unusable, 2 refused).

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
- `GET /admin/settings`: every setting with its value, kind (`ui` or `store`) and
  `updated_at`.
- `PATCH /admin/settings` with `{"key": "new value", ...}`: changes several settings at
  once, all or nothing. Values are trimmed and must not be empty; an unknown key, an
  empty or too long value is refused with 422 and nothing is saved. The keys are fixed
  in `app/settings.py`: they can be edited, never added or deleted.
- `POST /admin/reports/weekly` with an optional `{"week_start": "YYYY-MM-DD",
  "replace": false}`: builds and saves the weekly report (see below). 409 if that week
  already has a report and `replace` is not true; 502 if the model's grouping is
  unusable (nothing is saved); 422 for a week_start that is not a Monday or a week
  that is not over yet.
- `GET /admin/reports`: the saved reports, newest week first (id, week, created_at,
  number of groups, total inquiries). `GET /admin/reports/{id}`: one whole report.

Anyone who can reach the server can read these numbers and conversations, add or
delete documents in the bot's knowledge base, and send answers to customers. Until
authentication exists, run the API on the loopback address only:

```
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Do not use `--host 0.0.0.0` or put this app behind a public proxy. If the admin
interface is later served from a different domain, the API will also need a CORS
configuration that allows only that origin.
