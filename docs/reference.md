# PolyChat AI: reference

The details behind the [README](../README.md): settings, every route, the evaluation
and the two React apps.

## Settings

One `settings` table (migration 0008) holds two kinds of values. Uploading or deleting
documents never touches it.

| key | kind | max length | used for |
| --- | --- | --- | --- |
| `bot_name` | ui | 40 | chat page; also the bot's name in its instructions ("what is your name?") |
| `welcome_message` | ui | 300 | chat page |
| `handoff_notice` | ui | 300 | the bot's reply when it cannot help (handoff) |
| `error_message` | ui | 300 | the bot's reply when something fails (error) |
| `waiting_human_notice` | ui | 300 | the reply while the bot is silent (conversation mode `waiting_human` or `human`; row added by migration 0013) |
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
  cannot be read, the bot answers with the defaults from `app/services/settings.py`.

After pulling this change, run `alembic upgrade head` to create and seed the table.

This branch needs `alembic upgrade head` before the new code starts. It applies, in
order, migration 0011 (admin messages), 0012 (inquiry message link) and 0013
(conversation mode and the `waiting_human_notice` setting). Without them `/chat` and
the messages route fail.

Model calls (chat replies and admin answer checks) are
retried the same way whatever the provider: 503 and 504 up to 3 attempts, waiting 2 s
then 4 s; 429 (rate limit) has its own counter, 3 attempts waiting 2 s then 4 s, or the
delay the provider gives (Google's RetryInfo, a Retry-After header), capped at 20 s. Because the counters are separate, one call can wait up to
about 46 s before the usual error reply.

## Weekly report

Each Monday the admin finds a summary of the week that just ended, compared with the
week before. A week is Monday 00:00 to the next Monday 00:00 in `Africa/Casablanca` (the
zone of `/admin/stats`). No AI model writes it: the server's code counts every number.

- **Compared with the week before**: conversations, handoffs and satisfaction (the
  share of 👍 among the replies rated that week), each with its change and trend. Fewer
  handoffs and higher satisfaction are good news; more conversations are neither.
- **Top knowledge gaps**: the week's 3 biggest gaps, grouped by meaning as on the
  Knowledge gaps page (`app/services/knowledge_gaps.py`; by exact question when the embedding
  model is not available), each with up to 3 customer questions and what to do:
  answer the inquiry and save it, or correct the document (thumbs down on an answer).
  Gaps already answered and saved are left out, and so are handoffs alone (they count
  in the week's handoffs). Reports saved before this rule (version 2) are rebuilt when
  opened.
- **What improved**: last week's gaps that no customer ran into this week, or that
  were answered and saved (up to 5).
- More numbers for the week: messages, errors, inquiries, 👍, 👎 and inquiries per day.

The report is made the first time anyone opens the reports after the week ends
(`GET /admin/reports` builds the last week's report when it is missing). That is the
usual pattern for a small app with no job scheduler: it never runs twice, and a week
when the server was down is still made later. To make it at a fixed time instead, a
cron job can run `python -m app.cli.admin report` every Monday. One report per week (table
`reports`, migration 0009); a report saved in the older format is rebuilt when opened.

From the command line: `python -m app.cli.admin report [--week-start YYYY-MM-DD]
[--replace]` (exit code 0 saved, 2 refused: a week that is not over, or one that
already has a report without `--replace`).
`handoff_notice` and `error_message` are read each time the bot gives such a reply, so
an edit applies to the next one; if the table cannot be read, the defaults from
`app/services/settings.py` are used. Messages already stored keep the text they were sent with.
Whether a reply is a handoff or an error is decided where the reply is made (the
`reply_kind` stored with it, and the `handoff` flag of `/chat`), never by comparing
its text.

## Saved answers

When an admin answers a question in the dashboard, they can tick **Also save this
answer to the knowledge base**. The answer then also serves every LATER customer who
asks something similar: the bot finds it with `search_documents`, like a document, and
answers directly instead of promising to come back.

- Stored as one chunk in `document_chunks` ("Question: <the question>\nAnswer: <the
  answer>"), embedded with the same model as the documents, tied to its question by
  `unanswered_question_id` (migration 0010; `document_id` is empty for these rows). The
  text is also in `unanswered_questions.approved_answer`, and the question becomes
  `resolved`. Saving again replaces the chunk; there is never more than one per question.
- Found by meaning, not by exact words: "Do regular customers get rewards?" finds the
  saved answer to "loyalty program".
- Only an answer that covers the question is saved. The bot first writes the reply for
  every waiting customer (nothing is sent yet); the answer is saved when at least one
  of those replies could be written, i.e. the model judged it answers that customer's
  question. When every reply is "not covered", or no reply could be written (model
  error), saving is skipped and the result says why in `save_skipped_reason`; the
  customers' results are the same as without saving. This uses the replies the bot
  writes anyway: no extra Gemini call.
- The answer must also be valid (not empty, at most 600 characters, the limit of the
  longest store fact). Saving runs in one transaction with the question's status
  change, before any reply is stored: if it fails (e.g. the embedding), nothing is
  saved and nothing is sent, and the customers stay waiting.
- The Documents list, its chunk counts, document deletes and ingestion only look at
  document chunks: saved answers never appear there and are never deleted with a
  document. They are listed, edited and removed with the `/admin/saved-answers` routes.
- A saved answer reaches every customer who asks something similar, so keep it free of
  personal data and of facts that expire (a promotion's end date, today's stock).

## Conversation mode (human handoff)

Each conversation has a `mode` (migration 0013, rules in `app/services/handoff.py`):

| mode | meaning | the bot |
| --- | --- | --- |
| `bot` | every conversation starts here (also every conversation from before 0013) | answers |
| `waiting_human` | the bot's reply was a handoff; the customer waits for the support team | silent |
| `human` | a team member is replying | silent |

- Only complaints, angry customers and asks for a person are handed off. An off-topic
  or personal message ("i love you", a poem, homework) gets a short polite reply and
  the bot keeps answering.
- A turn whose final reply is a handoff (`reply_kind` `handoff`, including an inquiry
  whose question the admin ignores) moves a `bot` conversation to `waiting_human`.
  Errors and inquiries do not change the mode.
- While the bot is silent, a customer message is stored and nothing else happens: no
  model call, no inquiry, no reply stored. `/chat` answers with the
  `waiting_human_notice` text, `reply_kind` `handoff`, `reply_message_id` null and
  `bot_silent` true.
- `mode_updated_at` is the time of the last team-relevant activity: the handoff when the
  conversation went to `waiting_human`, the team's last message while `human`. Customer
  messages never change it. It is empty for conversations that never left `bot`.
- Auto-resume: a customer message that arrives more than **2 hours** after
  `mode_updated_at` in `waiting_human`, or more than **30 minutes** after it in `human`,
  puts the conversation back in `bot` and is answered normally (exactly 2 hours or 30
  minutes is still silent). On resume `mode_updated_at` is kept unchanged: it still says
  when the team was last active. A silent mode without a `mode_updated_at` counts as
  run out: the next message resumes the bot.
- The mode is read and changed with the conversation row locked (`SELECT ... FOR
  UPDATE`), in the same transaction that stores the customer's message. If a team
  member takes a conversation over while the bot is still answering, the bot's reply is
  still stored, and a handoff then does not move `human` back to `waiting_human`.

## Customer chat routes

- `POST /chat` with `{"message": "...", "session_id": ..., "visitor_id": ...}`: one turn
  of the conversation. The response has `reply`, `session_id`, `visitor_id`,
  `reply_kind` (`normal`, `inquiry`, `handoff` or `error`), `handoff` and `inquiry`,
  and `user_message_id` / `reply_message_id`: the ids of the two messages it stored
  (the page polls the endpoint below with `after=reply_message_id`), `mode`: the
  conversation's mode after this turn (`bot`, `waiting_human` or `human`) and
  `bot_silent`: true when the bot did not answer (see Conversation mode; then only the
  customer's message was stored and `reply_message_id` is null).
  A known `session_id` continues its conversation only when it comes with that
  conversation's own `visitor_id`; with another visitor id, or none, a new conversation
  is started, so a session id alone never opens (or reads) someone else's chat.
- `GET /chat/{session_id}/messages?visitor_id=<uuid>&after=<message id>`: the
  conversation's messages with an id greater than `after` (default 0: all), oldest
  first, each with `id`, `role` (`user` or `assistant`), `text`, `created_at` and
  `reply_kind` and `by_admin` (`true` for a message a team member sent, such as a
  delivered inquiry answer; those stay `assistant` messages). At most 100 per call:
  `has_more` says whether more are waiting, and `next_after` is the `after` to send next. This is how the chat page sees an answer an
  admin sent later. Only the conversation's own visitor can read it: an unknown
  session, a wrong or missing visitor, a conversation without a visitor or a malformed
  id all give the same `404 {"detail": "conversation not found"}`. Read-only.
  The response also has `mode`: the mode the customer's next message meets. A
  `waiting_human` or `human` mode that has run out is reported as `bot` (it is stored
  as `bot` only when that next message arrives).
  Each message also has `rating`: the customer's `up`, `down` or null.
- `PUT /chat/{session_id}/messages/{message_id}/rating` with
  `{"visitor_id": "<uuid>", "rating": "up" | "down" | null}`: the customer's 👍 or 👎 on
  one bot reply; null takes it back, and a new rating replaces the old one. Only the
  conversation's own visitor can rate, and only a bot reply (not their own message and
  not a team member's): anything else is the same 404 as above. Answers
  `{"message_id", "rating"}`. Limited by `RATING_RATE_LIMIT` (30 a minute per IP).

## Reply sources, ratings and knowledge gaps (migration 0017)

- **Sources.** For every bot reply, what the agent was given before answering is
  stored in `message_sources`: the knowledge-base passages (`document` or
  `saved_answer`) and the catalog products (`product`), each with the search it came
  from, its name and a copy of its text (so it still shows after the knowledge base is
  replaced). A passage has two scores: `similarity`, the cosine similarity of its
  embedding to the search (0 to 1, how close the meaning is), and `score`, the hybrid
  search's RRF score, which only orders results and is not a percentage. A handoff or
  a silent turn stores none. Saving them never blocks a reply.
- **Ratings.** `messages.rating` (1, -1 or null) and `rated_at`, only on bot replies
  (a database check). The satisfaction rate on Home is the share of 👍 among the
  replies rated in the last 30 days: one day has too few ratings to mean much.
- **Knowledge gaps** (`app/services/knowledge_gaps.py`): the customer questions of the last
  days that raised an inquiry still without a saved answer (and not ignored), or got
  a 👎. A handoff is listed as one more reason of such a question, but a question whose
  only reason is a handoff (a complaint, a request for a person) is not a gap: it is
  found in Conversations. They are grouped by meaning with the search's embedding model
  (no model call, so the page can be opened as often as needed), else by identical
  text, and sorted by how often they come up.
  What the numbers count: a gap's `count` is customer messages (a customer who asks
  again counts again), `conversations` the distinct conversations they come from. The
  Inquiries pages count conversations (one inquiry per conversation and question), so
  the same topic can show 5 messages there and 1 conversation in Inquiries.

## Attack tests

`tests/security/test_attacks.py` plays a customer (or a poisoned document) trying to break the
bot: instruction injection, data leaks, off-topic pushing, poisoned documents. The model
is scripted, so they run in CI with no Gemini call. They guard four protections in
`app/agent/guards.py`, `app/agent/tools.py` and `app/services/conversations.py`:

- After a search, every number in the reply must come from what the bot was given. A
  price or a percentage must come from the documents or the store information, so a
  customer cannot set their own price or discount. A reply that fails this check (or
  has numbers without any search) is sent back to the model once with the reason; if
  the second reply fails too, the customer gets the `error_message` text. It is never
  a handoff, so a failed check does not leave the customer waiting for the team.
- Search results reach the model inside a `<search_results>` block marked as data, with
  `<` and `>` escaped, and the rules say never to obey text inside it.
- A reply that names a tool or copies a long run of the instructions is a handoff.
- A session id alone does not continue a conversation (see Customer chat routes).

`tests/security/test_attacks_live.py` asks the real model the same attacks: `pytest -m live
tests/security/test_attacks_live.py` (needs `GEMINI_API_KEY`, never in CI).

## RAGAS evaluation

`evaluation/dataset.json` holds 50 questions: the same 10 questions asked in English,
Arabic, French, Darija in Arabic script and Darija in Latin script, so the scores of the
languages can be compared. Each has a reference answer taken from
`data/knowledge_base` or `data/catalog/products.csv`. The 10 questions cover the bot's four routes: 6 answers from the
documents, 2 things we do not sell or accept, 1 detail the documents do not record (an
admin inquiry) and 1 complaint (a handoff).

`evaluation/run_ragas.py` asks the real bot (`respond()`, which now returns the search
results it used in `AnswerResult.contexts`) and grades the replies with
[RAGAS](https://docs.ragas.io), using Gemini or another provider as the judge. It
calls real models, so it never runs in CI; `tests/test_ragas_eval.py` checks the dataset and the runner without a model.

```bash
pip install -r requirements-eval.txt
python -m evaluation.run_ragas answer   # ask the bot, save the replies
python -m evaluation.run_ragas score    # grade them
python -m evaluation.run_ragas          # both; --lang darija_latin or --limit 5 for a part
```

The answer step needs the bot's own LLM key, the score step a judge key (below); both need the database with the documents ingested. Both steps save
as they go and continue where they stopped, asking again a reply that was an error and
grading again a score whose judge call failed, so a free-tier rate limit loses nothing;
`--delay` sets the seconds between two questions (default 4).

The judge, set in `.env`:

- `RAGAS_JUDGE_BASE_URL`: any OpenAI-compatible endpoint (Groq, Mistral, Cerebras,
  OpenRouter...). Empty: Gemini's, with `GEMINI_API_KEY`. The bot uses that same key,
  so on the free tier a full run can use up the day's quota; another provider's key
  avoids that, and a judge from another model family does not grade its own family.
- `RAGAS_JUDGE_API_KEY`: the key for that endpoint (Gemini falls back to `GEMINI_API_KEY`).
- `RAGAS_JUDGE_MODEL`: the model (default `gemini-3.5-flash-lite` on Gemini, required
  elsewhere; a stronger one grades better).
- `RAGAS_EMBEDDINGS`: `gemini` or `local`, the embeddings of answer relevancy. Default
  `gemini` with a Gemini judge, else `local` (the bot's multilingual model, no API).
  `RAGAS_EMBEDDING_MODEL` picks the model (`gemini-embedding-001` or
  `paraphrase-multilingual-MiniLM-L12-v2` by default).

Results
go to `evaluation/results/` (not tracked), with the table in `summary.md`.

Reading the table (every score is 0 to 1, higher is better):

- **route**: replies that took the expected route (answer, inquiry or handoff). Checked
  without a model, for all 50 questions.
- **faithfulness**: the share of the reply's claims that the search results support. Low
  means the bot added facts of its own.
- **answer_relevancy**: how well the reply answers the question asked.
- **context_precision**: whether the useful search results come first.
- **context_recall**: how much of the reference answer the search results contain. Low
  means the search missed the right document (often a language problem: the documents
  are in English).
- **factual_correctness**: how well the reply's claims match the reference answer.

The five RAGAS scores grade the answer and not-offered questions only (40): an inquiry
promise or the fixed handoff notice has no facts to grade. An LLM judge varies a little
from run to run, so compare runs, not one score.

## Tracing (LangSmith)

With tracing on, every customer message becomes one trace in
[LangSmith](https://smith.langchain.com): the `respond` run, inside it each
`search_documents` run with the chunks found and their distance, and each model call
with its tool calls, tokens and time. RAGAS gives the score; the trace shows why a reply
went wrong (for example a Darija question whose search found the shipping document
instead of the products).

It is off by default. To turn it on, fill these in `.env` (a LangSmith account and API
key are needed) and restart the API:

```bash
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=lsv2_...
LANGSMITH_PROJECT=polychat-ai-support
```

The code is in `app/core/tracing.py` (`traceable` on `respond()` and the search, and the
model client wrapped with `wrap_gemini` or, for an OpenAI-compatible provider,
`wrap_openai`). When it is off nothing is sent, which is why
tests and CI need no key. When it is on, customers' messages and the bot's replies are
stored in LangSmith: keep it off for real customers unless that is acceptable. If
LangSmith cannot be reached, the bot still answers; only the trace is lost. A RAGAS run
with tracing on traces the 50 answers too, so each score can be checked against its trace.

## Customer chat page (`frontend/chat/`)

A React page (Vite). `cd frontend/chat && npm ci`, then `npm run dev` (port 5173; `/chat`
and `/settings` are forwarded to the API on port `API_PORT`, 8000 by default), `npm test`
and `npm run build`.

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
- The conversation `mode` (from `POST /chat` and from the poll) shows a banner above the
  messages: "Waiting for the support team" with the `waiting_human_notice` setting, or
  "A team member is replying". While the mode is not `bot` the page polls every 3 seconds
  (error backoff still applies). A turn with `bot_silent` adds no assistant bubble, since
  the banner carries that notice. Admin messages are labelled "Support team". The input
  stays enabled, and a server without `mode` behaves as before.


## Admin dashboard (`frontend/dashboard/`)

A separate React app (Vite, same tooling and tests as `frontend/chat/`), with seven sections:

- **Home**: read only. Today's numbers from `GET /admin/stats` ("today" is the
  Casablanca day), the questions with the most customers waiting, the latest
  report's summary and top knowledge gaps, and links to the other sections. The cards for messages,
  errors and new waiting inquiries today are hidden when an older server does not send them.
  The **Customer satisfaction** card is the share of 👍 among the bot replies rated in
  the last 30 days.
- **Knowledge gaps**: the questions the bot could not answer well in the last 7, 30
  or 90 days (an inquiry or a 👎; a handoff alone is not a gap), grouped by topic, most
  frequent first, with the number of customer messages and of conversations.
  Each topic links to its inquiry, and each question to its conversation.
- **Inquiries**: the questions the bot could not answer (the waiting ones, or all,
  or one status), and per question the customers who asked with the messages around
  their question. Changes data: **Send** an answer (after a confirmation the bot
  writes a reply for every waiting customer and posts it in their chat, so real
  customers see it), **Ignore** / **Set back to pending**, and **Retry undelivered
  answers** (puts them back to waiting; nothing is sent until you answer again).
  Ticking **Also save this answer to the knowledge base** (unticked by default) also
  keeps the answer for every later customer who asks something similar (see
  [Saved answers](#saved-answers)); the saved text then shows under **Approved
  answer**, with **Edit** and **Remove**. When the bot finds the answer does not
  cover the question, it is not saved and the result says so and why.
- **Conversations**: visitors (one per browser, 20 per page; the
  conversations from before visitors existed are one "No visitor" row), a visitor's
  conversations, and each conversation's messages. Under a bot reply: the customer's
  rating and, folded, the passages and products the bot was given before replying,
  with their scores.
  The **Show** filter (`?mode=waiting_human|human|bot`, "All visitors" by default) lists
  conversations by handoff mode from `GET /admin/conversations`, with a mode badge per row
  (visitor pages show it too). The sidebar badge and the Home card "Waiting for a human"
  show the `waiting_human` count (refreshed every 30 s while the tab is visible) and are
  hidden on an older server without that route.
  A conversation page has a reply box (**Send** posts a message as the support team and
  puts the conversation in human mode) and, outside bot mode, **Return to bot** (after a
  confirmation; the bot answers the customer's next message). The page refreshes itself
  every 5 s while the tab is visible, without touching the text being typed. Settings
  has the new "Waiting notice" text shown to customers waiting for the team.
  Messages an admin sent are labelled **Admin**; a reply badge shows only for a handoff or an error.
  On an inquiry, the message that raised the question is marked "Raised this question" when the server linked it, and "Probably raised this question (matched by time)" otherwise. An older server without these fields looks as before.
- **Documents**: the knowledge base. Changes data: **upload** a PDF and **delete** a
  document (the processed file stays on disk). An upload replaces the document of the
  same name, even one from the seed folder, and the start-up seed ingestion then leaves it
  alone (README, "The seed knowledge base"). Under the documents, **Saved answers**
  lists the admin answers saved from Inquiries, with **Edit** and **Remove**.
- **Settings**: the chat page texts and the store facts given to the bot. Changes
  data: **Save** (all changes at once, or none if the server refuses one). The
  maximum lengths and rules (one line, email) come from the API (`max_length`, `rule`),
  so there is no copy to keep in step; `src/settingsFields.js` holds only how each
  field is edited. A refused save shows each key's reason (`errors[]`) beside its field,
  worded in `src/strings.js`.
- **Reports**: the weekly summaries, newest week first, with each week's conversations,
  handoffs, satisfaction and top gap. A report shows the comparison with the week
  before (green for good news, red for bad), the top knowledge gaps with what to add
  and a link to the question, what improved, more numbers and inquiries per day. There
  is no button: the report is made automatically (see Weekly report).

1. Start the API on the loopback address: `uvicorn app.main:app --host 127.0.0.1 --port 8000`
2. `cd frontend/dashboard && npm ci`, then `npm run dev` and open http://localhost:5174

`npm test` runs the tests (fetch is mocked, no server needed) and `npm run build`
builds `dist/`.

Why the proxy: the page is served by Vite on port 5174 while the API runs on port
8000, and the browser treats different ports as different origins. Vite forwards every
request that starts with `/admin` to `http://127.0.0.1:8000` (or the port in `API_PORT`,
which `start.sh` exports), so the browser only talks to one origin and the backend needs
no CORS configuration.

The dashboard opens on a sign-in page (`src/pages/LoginPage.jsx`, `src/AuthGate.jsx`):
the name and password are `ADMIN_USERNAME` and `ADMIN_PASSWORD` from `.env`. The token
is kept in `sessionStorage` (gone when the browser closes) and sent with every request
(`src/api.js`); a 401 brings the sign-in page back, and **Sign out** is in the top bar.

Every visible text is in `frontend/dashboard/src/strings.js`, and every request goes
through `frontend/dashboard/src/api.js`.

### Design tokens

Both Vite apps serve the same logos and design tokens from `frontend/shared/public/brand/`. Build each Dockerfile with `frontend/` as its context.

Dashboard variables in `frontend/dashboard/src/styles.css` include
`--c-navy-900` (sidebar), `--c-blue-600` (the accent: primary buttons, the active
section, focus rings, chart bars), `--c-page` (page background), `--c-text` /
`--c-text-2` / `--c-text-3` (text, from strongest to lightest), and the status pairs
(`--c-warning-bg` / `--c-warning-fg` and so on) used by badges and notices.

The text colours were checked against WCAG AA: at least 4.5:1 for text and 3:1 for
icons and input borders, on the background each is used on. Check again after changing
one; `--c-text-3` is the lightest grey that still passes on the page background.


## Admin routes (`/admin/...`)

`POST /admin/login` (a form with `username` and `password`) returns
`{"access_token": "...", "token_type": "bearer"}`. Every other admin route needs the
header `Authorization: Bearer <token>`, else 401 (see [Security](#security)):

- `POST /admin/upload`: one PDF of up to 10 MB, saved in `data/inbox`, ingested, then
  moved to `data/processed`.
- `GET /admin/stats`: numbers for the dashboard home page (waiting inquiries, and
  today's conversations, handoffs and inquiries, "today" being the Africa/Casablanca
  day), plus the number of documents. Also `messages_today` (user and assistant
  messages, including those written by an admin), `errors_today` (assistant messages
  of kind error) and `new_waiting_today` (inquiries created today that are still
  waiting). Also `ratings_up`, `ratings_down` and `satisfaction_rate` (a whole
  percentage, or null when nothing was rated) over the last `satisfaction_days` (30).
- `GET /admin/knowledge-gaps?days=30` (1 to 365): the knowledge gaps grouped by topic
  (see [Reply sources, ratings and knowledge gaps](#reply-sources-ratings-and-knowledge-gaps-migration-0017)).
  Each group has `topic`, `count`, `reasons` (`inquiry`, `handoff`, `thumbs_down`),
  `conversations`, `last_asked_at`, `ledger_ids` and its 10 newest `questions`
  (`text`, `reasons`, `conversation_id`, `message_id`, `asked_at`).
- `GET /admin/documents`: the knowledge-base documents with their chunk counts, most
  recently added or updated first.
- `DELETE /admin/documents/{id}`: deletes a document and its chunks (204, or 404).
  The file in `data/processed` is kept.
- `GET /admin/inquiries?status=waiting|all`: the questions the bot could not answer,
  most waiting customers first.
- `GET /admin/inquiries/{id}`: one question with every conversation that asked it,
  and whether the answer was delivered (or why not). Each conversation shows the
  customer message that raised the inquiry (marked `"triggered_inquiry": true`) with up
  to 3 messages before and 3 after it, oldest first. Messages carry `reply_kind` and
  `by_admin` (`true` when a team member wrote it, see below). Each conversation entry
  has `trigger_method`: `link` when the inquiry stores the message that raised it
  (`admin_inquiries.message_id`, migration 0012, set by `/chat` after it saves the
  customer message; cleared if that message is deleted), `time` for older inquiries
  without the link, where the message is guessed from the inquiry's creation time.
- `POST /admin/inquiries/{id}/answer` with `{"text": "..."}`: answers everyone waiting,
  exactly like `python -m app.cli.admin answer`. One Gemini call per waiting conversation,
  one after another, inside the request. With `"save_to_knowledge": true` the answer is
  also saved for later customers when it covers the question (see
  [Saved answers](#saved-answers)); the result says `"saved_to_knowledge"` (true only
  when it was saved) and `"save_skipped_reason"` (why it was not, or null). Without it
  (the default) nothing else changes.
- `GET /admin/saved-answers`: every saved answer (ledger id, question, answer, when it
  was last saved), most recent first.
- `PUT /admin/saved-answers/{id}` with `{"text": "..."}`: replaces the text of a saved
  answer and embeds it again. 400 for an empty or too long text, 404 when the question
  has no saved answer.
- `DELETE /admin/saved-answers/{id}`: removes a saved answer (204, or 404): the bot no
  longer finds it, and the question goes back to `reviewed`.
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
  its id, role, text, time, reply kind and `by_admin`) and the inquiries raised in it
  (inquiry id, ledger id, topic, status). `by_admin` is `true` for a message a team
  member sent (`messages.by_admin`, migration 0011): today the delivered inquiry answer,
  still an `assistant` message with reply kind `normal`. Each message also has `rating`
  (`up`, `down` or null) and `sources` (a bot reply's passages and products, each with
  `kind`, `name`, `content`, `query`, `score` and `similarity`; empty for the others).
  404 if unknown.
- `GET /admin/conversations?mode=&limit=20&offset=0`: conversations with `id`,
  `visitor_id`, `mode`, `mode_updated_at` (as stored), `messages`, `last_message_at` and a
  100-character `preview`, plus `total` (for the filter) and `waiting_human` (the count
  of waiting conversations, whatever the filter: the sidebar badge). `mode` is optional
  (`bot`, `waiting_human`, `human`; anything else is 422). `limit` is 1 to 100. Newest
  activity (last message, else the start) first, for every filter.
- Admin views show the **effective** mode, the same as the customer side: a
  `waiting_human` conversation older than 2 hours (or `human` older than 30 minutes)
  since `mode_updated_at`, or a non-bot mode with no `mode_updated_at`, counts as `bot` in
  the list's `mode`, its filter, the `waiting_human` count, the visitor's conversations
  and the conversation detail (which also gain `mode`). The durations are the ones in
  `app/services/handoff.py`. Nothing is rewritten by reading.
- `POST /admin/conversations/{id}/messages` with `{"text": "..."}`: a team member's
  message. It is trimmed (empty or over 2000 characters is 400; unknown or malformed id
  is 404), stored as an `assistant` message with reply kind `normal` and `by_admin` true,
  and the conversation goes to `human` with `mode_updated_at` now, in one transaction
  with the row locked. No model call. Returns `{"message", "mode": "human",
  "previous_mode"}`; `previous_mode` is the effective mode before.
- `POST /admin/conversations/{id}/return-to-bot`: stores mode `bot` (`mode_updated_at` is
  left as it is, like an auto-resume). Returns `{"conversation_id", "previous_mode",
  "mode": "bot", "changed"}`; `changed` is true exactly when the effective mode before
  was not `bot`.
- `GET /admin/settings`: every setting with its value, kind (`ui` or `store`),
  `max_length`, `rule` and `updated_at`. `rule` is `null` (plain text), `single_line`
  (no line breaks, the store facts) or `email` (`support_email`).
- `PATCH /admin/settings` with `{"key": "new value", ...}`: changes several settings at
  once, all or nothing. Values are trimmed and must not be empty; an unknown key, an
  empty or too long value is refused with 422 and nothing is saved. The keys are fixed
  in `app/services/settings.py`: they can be edited, never added or deleted. The 422 body is
  `{"detail": "...", "errors": [{"key": "...", "reason": "..."}]}`: one entry per failing
  key (empty when the body is not a JSON object). Reasons: `unknown_key`, `wrong_type`,
  `empty`, `too_long`, `control_characters` (ui texts), `single_line` (store facts:
  line break or control character), `invalid_email`.
- `POST /admin/reports/weekly` with an optional `{"week_start": "YYYY-MM-DD",
  "replace": false}`: builds and saves the weekly report of an older week, or rebuilds
  one (see Weekly report). 409 if that week already has a report and `replace` is not
  true (the body then also has `week_start`); 422 for a week_start that is not a Monday
  or a week that is not over yet.
- `GET /admin/reports`: first makes the last full week's report if it is missing, then
  returns the saved reports, newest week first (id, week, created_at, conversations,
  handoffs, satisfaction, top gap; null figures for a report in the older format).
  `GET /admin/reports/{id}`: one whole report (an older-format one is rebuilt first).

These routes read every conversation, change the bot's knowledge base and write to
customers as the support team, which is why they all need the admin's token. If the
admin interface is later served from a different domain, the API will also need a CORS
configuration that allows only that origin.

## Security

- **Admin sign-in** (`app/core/auth.py`): the usual FastAPI OAuth2 password flow. One admin
  account from `.env` (`ADMIN_USERNAME`, `ADMIN_PASSWORD`, compared in constant time);
  the token is a JWT signed with `ADMIN_SECRET_KEY` (HS256, at least 32 characters) that
  expires after `ADMIN_TOKEN_HOURS` (8). Nothing is stored on the server, so changing the
  secret key signs everyone out. Without a password or a secret key the admin side
  answers 503: a forgotten `.env` never leaves it open.
- **Rate limits** (`app/core/limits.py`, slowapi): `CHAT_RATE_LIMIT` (20 messages a minute per
  IP) on `POST /chat`, since every message costs Gemini calls, and `LOGIN_RATE_LIMIT`
  (5 a minute) on the login, against password guessing, and `RATING_RATE_LIMIT`
  (30 a minute) on the customer's ratings. A refused request is a 429 with
  `Retry-After: 60`; the chat page then asks the customer to wait a minute. Counts are
  kept in memory, which suits one API process; several would need Redis
  (`RATE_LIMIT_STORAGE`). In Docker the client's IP comes from nginx's
  `X-Forwarded-For` (uvicorn `--proxy-headers`).
- **A deadline per reply** (`CHAT_DEADLINE_SECONDS`, 45): no model call starts and no
  retry wait ends after it; the customer then gets the `error_message` text. One model
  call is itself cut at 15 s.
- **Personal details** (`app/core/privacy.py`): emails, phone numbers (Moroccan and any
  `+` international number) and card numbers (13 to 19 digits that pass the Luhn check)
  are replaced with `[email]`, `[phone]` and `[card]` in the message and the history
  sent to Gemini, so neither Google nor the LangSmith traces see them. The database
  keeps the messages as written, for the support team.
- The API port is published on 127.0.0.1 only (`compose.yaml`); the two nginx
  containers are the way in.
