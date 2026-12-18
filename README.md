<p align="center">
  <img src="assets/brand/polychat-logo.svg" width="360" alt="PolyChat AI" />
</p>

Multilingual RAG customer support bot, including Moroccan Darija.

## Demo

Demo video coming soon.

## Screenshots

- Customer chat page — screenshot coming soon.
- Admin dashboard — screenshot coming soon.

## About PolyChat AI

MoroccoTech is the fictional Moroccan electronics store used to test the bot.

Customers write in
English, French, Arabic or Darija (in Arabic or Latin letters); the agent answers from
the store's own data, asks the team when the data has no answer, and hands angry
customers to a person. An admin dashboard lets the team answer, edit the knowledge base
and read weekly reports.

- **Agent**: a [LangGraph](https://langchain-ai.github.io/langgraph/) state machine
  around an LLM (Gemini by default, or any OpenAI-compatible API) with four tools: product lookup (SQL), document search (hybrid RAG),
  ask the team, hand over to a person.
- **Grounded answers**: prices and stock come from a products table, never from the
  model; every number in a reply must appear in what the agent was given, or the reply
  is sent back once and then refused.
- **Hybrid retrieval**: pgvector (HNSW) and Postgres full-text search, merged with
  Reciprocal Rank Fusion, over heading-aware chunks, with a multilingual embedding model
  chosen by benchmark.
- **Human in the loop**: unanswered questions are grouped for the team; their answer
  goes back to every waiting customer and can be saved as new knowledge.
- **Measured**: a 50-question RAGAS set in five languages, an embedding benchmark,
  attack tests (prompt injection, poisoned documents, data leaks) and LangSmith tracing.
- **Production basics**: admin sign-in (JWT), rate limits, a deadline per reply,
  personal details masked before the model, Docker Compose, CI running 1,042 Python
  tests and 295 React tests (see [Tests and CI](#tests-and-ci) for how they are counted).

## Architecture

```mermaid
flowchart LR
    customer([Customer]) --> chat[Chat page<br/>React]
    admin([Support team]) --> dash[Admin dashboard<br/>React]
    chat -->|POST /chat<br/>rate limited| api
    dash -->|/admin/*<br/>JWT| api

    subgraph api[FastAPI]
        mask[Mask emails, phones,<br/>card numbers] --> agent[LangGraph agent]
        agent --> guards[Guards: invented numbers,<br/>leaked instructions]
    end

    agent <-->|tool calls| llm[(LLM<br/>Gemini by default)]
    agent -->|lookup_products| products[(products)]
    agent -->|search_documents| hybrid{{Hybrid search<br/>vector + keywords, RRF}}
    hybrid --> chunks[(document_chunks<br/>pgvector HNSW + GIN)]
    agent -->|raise_admin_inquiry| inquiries[(inquiries)]
    agent -->|transfer_to_human| modes[(conversation mode)]

    dash -->|upload PDF| ingest[Chunk by headings<br/>embed MiniLM] --> chunks
    csv[products.csv] -->|python -m app.services.catalog| products
    agent -.->|traces| langsmith[(LangSmith)]
```

All tables live in one Postgres 16 database with pgvector; the schema comes only from
Alembic migrations.

### The agent graph

`respond()` in `app/agent/respond.py` runs this graph (`app/agent/graph.py`, drawn by
`agent_graph().get_graph().draw_mermaid()`):

```mermaid
flowchart TD
    start([start]) --> agent
    agent -->|tool calls| tools
    tools -->|results| agent
    tools -->|inquiry without a topic| handoff
    agent -->|transfer_to_human or too many turns| handoff
    agent -->|text reply| check
    agent -->|past the deadline| done([reply])
    check -->|ok| done
    check -->|wrong numbers, one retry left| agent
    check -->|still wrong| done
    check -->|empty or leaks the rules| handoff
    handoff --> done
```

- **agent**: one model call with the rules, the store facts and the conversation.
- **tools**: runs `lookup_products`, `search_documents`, `raise_admin_inquiry`; their
  results go back to the model inside data blocks it is told never to obey.
- **check**: the guards. A reply with numbers that no result contains (a price, a
  discount, a delay) goes back to the model once with the reason; a second failure
  becomes the error message, never an invented fact.
- **handoff**: the conversation waits for a person (`waiting_human`), and the bot stays
  silent until the team answers or the wait runs out.

## Evaluation

### Embedding models

`evaluation/embedding_benchmark.py` embeds the dataset questions whose answer is in a
knowledge-base document and checks whether the right document's chunk comes first
(hit@1) or in the first three (hit@3). Same questions in five languages, against the
English documents.

**Measured on an earlier knowledge base** (6 documents, before the current 22): the
model choice still holds, the numbers will move with the current documents. Not re-run
for this README: a full run took longer than a few minutes here (more than 5 minutes,
the first time with a model download).

| model | en | ar | fr | darija (Arabic letters) | darija (Latin letters) | all |
|---|---|---|---|---|---|---|
| BAAI/bge-small-en-v1.5 (before) | 0.75 / 1.00 | 0.25 / 0.75 | 0.50 / 0.75 | 0.25 / 0.50 | 0.00 / 0.50 | 0.35 / 0.70 |
| intfloat/multilingual-e5-small | 0.75 / 1.00 | 0.75 / 1.00 | 0.50 / 1.00 | 0.50 / 1.00 | 0.00 / 0.75 | 0.50 / 0.95 |
| **paraphrase-multilingual-MiniLM-L12-v2 (now)** | 0.75 / 1.00 | 0.75 / 1.00 | 0.75 / 1.00 | 0.75 / 1.00 | 0.50 / 0.75 | **0.70 / 0.95** |

Each cell is hit@1 / hit@3 (20 questions, 4 per language). It is a small set: it picks
between models, it is not a published score. Run it with
`python -m evaluation.embedding_benchmark` (no API key needed).

### RAGAS

`evaluation/dataset.json`: 50 questions (10 questions in five languages) about the
current knowledge base and catalog, covering the four routes: answer from the documents
or the catalog, not something we sell, a detail the documents do not record (inquiry), a
complaint (handoff). `evaluation/run_ragas.py` asks the real bot and grades it with
[RAGAS](https://docs.ragas.io). The judge is Gemini by default, or any
OpenAI-compatible provider set with `RAGAS_JUDGE_BASE_URL`, `RAGAS_JUDGE_API_KEY` and
`RAGAS_JUDGE_MODEL` in `.env`, so grading does not spend the bot's Gemini quota. With the database migrated, the catalog loaded and the documents ingested:

```bash
pip install -r requirements-eval.txt
GEMINI_API_KEY=... python -m evaluation.run_ragas   # resumable; the table goes to evaluation/results/summary.md
```

| metric | score | measured on |
|---|---|---|
| route (expected answer, inquiry or handoff) | 50/50 | all 50 questions, five languages |
| faithfulness | 0.94 | 19 graded replies (English, Arabic, 4 French) |
| answer_relevancy | 0.90 | 20 graded replies (same) |
| context_precision | 0.85 | 19 graded replies (same) |
| context_recall | 0.88 | 19 graded replies (same) |
| factual_correctness | 0.65 | 20 graded replies (same) |
| any metric, Darija (Arabic script and 3arabizi) and 6 French questions | not measured | the free-tier judge quota (500 requests a day) ran out |

Per language, on the replies graded: English faithfulness 0.95, answer_relevancy 0.86,
context_precision 0.86, context_recall 0.90, factual_correctness 0.65; Arabic 0.93,
0.92, 0.83, 0.88, 0.66.

Measured on 2026-12-12 on a disposable Postgres (migrated, the 104-product catalog
loaded, the 22 seed documents ingested). Bot model `gemini-3.5-flash-lite`; RAGAS 0.4.4
judge `gemini-3.5-flash-lite`, judge embeddings `gemini-embedding-001`. Commands:

```bash
python -m evaluation.run_ragas answer --delay 16   # all 50 replies; the route check needs no judge
python -m evaluation.run_ragas score --delay 20    # stopped by the daily quota after 24 of the 50
```

What was and was not graded: the route of all 50 replies was checked. RAGAS grades only
the "answer" and "not offered" questions (inquiry and handoff replies are checked by
route alone). Of the 24 questions scored before the quota ran out, 20 were graded. Some
single grades failed (one judge reply too long, two rate-limited); those are left out
of the means, hence 19 or 20. The 26 remaining questions (fr-05 to fr-10 and all 20
Darija ones) were not graded. Rerun `score` after the quota resets: it skips what is
already graded and grades again what failed.

It makes a few hundred model calls, so it never runs in CI.
What each metric means: [docs/reference.md](docs/reference.md#ragas-evaluation).

## Run it

### With Docker (everything)

```bash
cp .env.example .env      # then fill in any LLM API key, the database and the admin password
docker compose up --build
```

Any LLM API works: Gemini is the default (`GEMINI_API_KEY` alone is enough), and
`LLM_PROVIDER=openai` with `LLM_BASE_URL` covers OpenAI and every OpenAI-compatible API
(Groq, OpenRouter, Mistral, a local Ollama, LM Studio or vLLM). `.env.example` has ready
examples. Tool-calling quality differs by model: re-run [RAGAS](#ragas) after switching.

- Chat page: http://localhost:8080
- Admin dashboard: http://localhost:8081 (sign in with `ADMIN_USERNAME` / `ADMIN_PASSWORD`)
- API: http://127.0.0.1:8000/docs

On start the API applies the migrations, loads `data/catalog/products.csv` and indexes
the knowledge base: `data/knowledge_base` is the seed knowledge base, and every start
ingests it (files that did not change are skipped). The first start also downloads the
embedding model, once, into a volume, so it takes a few minutes before the API answers.
Documents uploaded in the dashboard are never overwritten by the seed (see
[The seed knowledge base](#the-seed-knowledge-base)).

### For development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
./start.sh
```

`start.sh` starts the database in Docker, migrates, loads the catalog and the seed
knowledge base, then the API (:8000), the chat page (:5173) and the dashboard (:5174);
the two pages reload on save. On Windows, run it from Git Bash or WSL.

Port 8000 taken? Set `API_PORT` (in `.env` or in the shell, the shell wins):
`API_PORT=8001 ./start.sh` starts the API on 8001 and both Vite dev servers forward
to it. `./start.sh --print-api-port` shows the port it would use without starting
anything. Docker Compose ignores `API_PORT`: there the API stays on 8000.

Every command reads `.env` (when the file exists), whatever your shell has set: a
variable that is already in the environment wins over the file.

Useful commands:

```bash
python -m app.services.catalog              # reload the products from data/catalog/products.csv
python -m app.ingestion.ingest_folder data/knowledge_base --keep   # load the seed knowledge base
python -m app.ingestion.ingest refresh      # re-chunk and re-embed what changed
python -m app.retrieval.embeddings          # re-embed after changing EMBEDDING_MODEL
python -m evaluation.embedding_benchmark    # compare embedding models
python -m evaluation.run_ragas              # RAGAS (needs GEMINI_API_KEY)
pytest                                      # the Python tests (needs the database)
ruff check .
```

### The seed knowledge base

`data/knowledge_base` (Markdown and PDF files) is the seed: what a new installation
starts with. `start.sh` and the Docker image ingest it on every start with
`python -m app.ingestion.ingest_folder data/knowledge_base --keep`, after the catalog.
A file's name without its extension is the document's identity, and a file whose text
did not change is skipped, so a start with nothing new takes a few seconds. A new file
in the folder, or an edited one, reaches the database at the next start.

The dashboard works on the same documents, and the same name means the same document:
uploading `returns.pdf` replaces the seed's `returns.md`. The seed never takes it back:
each document records whether its text came from the seed or from an upload, and a seed
file whose document was uploaded is reported as `protected` and left alone. Two things
to know:

- A document deleted in the dashboard comes back at the next start if its seed file is
  still in the folder (delete the file from the folder to remove it for good).
- A database filled before this rule existed counts its documents as uploads: they
  follow the seed again as soon as the seed file has exactly the stored text, and
  otherwise stay as they are (delete the document in the dashboard to get the seed's
  version back).

### Configuration (`.env`)

| variable | default | what it does |
|---|---|---|
| `LLM_PROVIDER` | `gemini` | `gemini`, or `openai` for any OpenAI-compatible API |
| `LLM_API_KEY` | `GEMINI_API_KEY` with `gemini` | the provider's key (required) |
| `GEMINI_API_KEY` | | the Gemini key, when `LLM_API_KEY` is empty |
| `LLM_BASE_URL` | OpenAI | `openai` only: the API address (Groq, Ollama...) |
| `API_PORT` | `8000` | the API's port for `start.sh` and the Vite dev servers (not Docker) |
| `DATABASE_*` | | Postgres name, user, password, host, port (required) |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | `admin`, none | the dashboard's sign-in |
| `ADMIN_SECRET_KEY` | none | signs the admin tokens (32+ characters) |
| `LLM_MODEL` | `gemini-3.5-flash-lite` with `gemini` | the agent's model (required with `openai`) |
| `EMBEDDING_MODEL` | `paraphrase-multilingual-MiniLM-L12-v2` | any 384-dimension model |
| `CHAT_RATE_LIMIT`, `LOGIN_RATE_LIMIT`, `RATING_RATE_LIMIT` | `20/minute`, `5/minute`, `30/minute` | per client IP |
| `CHAT_DEADLINE_SECONDS` | `45` | the longest a customer waits for a reply |
| `LANGSMITH_TRACING`, `LANGSMITH_API_KEY` | off | tracing (keeps customers' messages) |

The full list is in `.env.example`.

## Embed the widget

A store adds the chat to its own site with one line, before `</body>`:

```html
<script src="https://CHAT_HOST/widget.js" defer></script>
```

`CHAT_HOST` is wherever the chat page is served (http://localhost:8080 with Docker,
http://localhost:5173 with `start.sh`). The script draws a round chat button in the
bottom-right corner; clicking it opens a 380×600 panel (full screen on phones) with the
chat page in an iframe (`/?embed=1`). Optional attributes on the script tag:

| Attribute | Values | Default |
|---|---|---|
| `data-position` | `right` or `left` | `right` |
| `data-color` | a hex colour such as `#0f3d3e` | `#6934ce` |
| `data-label` | the button's accessible name | `Open chat` |

Try it on the demo store page: http://localhost:8080/demo/store.html (Docker) or
http://localhost:5173/demo/store.html (`start.sh`).

The widget lives in `frontend/chat/public/widget.js` (plain JavaScript, no build step,
drawn in a Shadow DOM). It only reacts to messages from the chat's own origin.

Known limit: any website can embed the widget, and its visitors talk to your bot. A
per-store allowlist of domains is a future feature.

## Design decisions

- **Products in SQL, policies in RAG.** Prices and stock change and must be exact, so
  they are rows (`products`, loaded from a CSV) read by a lookup tool. Embeddings are for
  text written in sentences: delivery, returns, warranty, payment.
- **Hybrid search with RRF.** Vectors find the same meaning in other words or another
  language; keywords find exact words vectors blur ("H2", "PayPal", a city). Reciprocal
  Rank Fusion merges the two rankings without tuning how a cosine distance compares
  with a text rank. Words found in more than half of the chunks ("the", "and") are left
  out of the keyword query, so the same rule works in every language.
- **Chunks follow the headings.** A chunk never mixes two topics, starts with its heading
  path ("Returns > Refunds"), and stays under 500 characters, the embedding model's
  128-token window.
- **The model never has the last word on numbers.** The number guard checks every
  figure in a reply against the tool results and the store facts.
- **Off-topic is declined, not handed over.** "I love you" gets a polite answer; only
  complaints and requests for a person reach the team.
- **Search queries in English.** The documents are English and the model translates
  well, which helps the keyword half of the search; the multilingual embeddings still
  match a query left in Darija.

## Project layout

```
app/
  main.py               builds the FastAPI app and mounts the routers
  api/                  the routes: chat.py, and admin/ with one file per dashboard page
  cli/                  the admin command line
  agent/                the LangGraph agent: prompts, tools, guards, model calls
  services/             conversations, inquiries, catalog, settings, reports, with their SQL
  ingestion/            PDF and Markdown to heading-aware chunks
  retrieval/            the embedding model and hybrid search (pgvector + full-text, RRF)
  core/                 database, sign-in, rate limits, masking, tracing
migrations/             Alembic, the only source of the schema
data/knowledge_base/    the seed knowledge base: the store's policies (20 Markdown documents and 2 PDFs)
data/catalog/           products.csv (104 products, prices in MAD, stock)
evaluation/             RAGAS set and runner, embedding benchmark
frontend/chat/          customer chat (React, Vite)
frontend/dashboard/     admin dashboard (React, Vite)
frontend/shared/        shared icons, brand assets and interface styles
tests/                  pytest, in the same folders as app/, plus attacks, schema and layers
```

## Tests and CI

GitHub Actions runs, on every push: ruff, the Python tests against a real
Postgres + pgvector (with the real embedding model for the retrieval tests), the
migrations down and up again, both React apps' tests and builds, and the three Docker
images. The model is scripted in the tests, so CI needs no API key;
`pytest -m live` runs the attack tests against the real model of `.env`.

How many (2026-12-17, this branch):

- Python: `pytest --collect-only -q` reports `1126/1177 tests collected (51
  deselected)`. CI runs the 1,126; the 51 deselected are the `live` tests
  (`pytest.ini` excludes them), which call the real model and never run in CI. A
  parametrized test counts once per parameter set, as pytest counts it.
- React: `npx vitest run` reports 179 tests in `frontend/dashboard` and 141 in `frontend/chat`
  (the chat count is from 2026-12-17).

## More

[docs/architecture.md](docs/architecture.md) follows one customer message through the files and
gives the rule between the layers.

[docs/reference.md](docs/reference.md) covers the rest: the settings, every customer
and admin route, conversation modes and handoff, saved answers, weekly reports, attack
tests, RAGAS metrics, tracing and both React apps.
