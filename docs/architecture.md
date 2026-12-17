# Architecture

The backend is in layers, one folder each under `app/`. This page follows one customer
message through them, then gives the rule that keeps them apart.

## The journey of one customer message

A customer types "How much is the K1?" and the chat page sends `POST /chat`.

1. `app/main.py` builds the app at startup, and hands the request to the chat routes.
2. `app/core/limits.py` counts the request for this IP address and answers 429 when there
   are too many.
3. `app/api/chat.py` validates the body (a message of 1 to 2,000 characters, two optional
   ids) and calls `chat_turn()`.
4. `app/agent/respond.py` runs the whole turn: `chat_turn()` stores the conversation, and
   `respond()` inside it writes the answer.
5. `app/services/conversations.py` finds the conversation and its visitor, or creates them,
   then reads the last messages; at the end of the turn it stores the question and the reply.
6. `app/services/handoff.py` says who answers: if the team has the conversation, the
   message is stored and the bot stays silent.
7. `app/core/privacy.py` hides emails, phone numbers and card numbers before the model sees
   the text.
8. `app/services/settings.py` gives the store's facts and the bot's name, read on every
   question.
9. `app/agent/prompts.py` puts the rules and those facts together as the model's
   instructions.
10. `app/agent/graph.py` decides what happens next at each step: call the model, run a tool,
    check the reply, or hand over.
11. `app/agent/llm.py` makes each model call, with its retries and its deadline, through
    the adapter of the provider in `.env` (`app/agent/providers/`: Gemini by default, or
    any OpenAI-compatible API). The messages and tools are in a provider-neutral form
    (`app/core/llm_types.py`) until the adapter converts them.
12. `app/agent/tools.py` runs the tool the model asked for and returns the result as a block
    of data.
13. `app/services/catalog.py` looks the K1 up in the products table (the `lookup_products`
    tool).
14. `app/retrieval/search.py` searches the documents by meaning and by keywords when the
    question is about delivery, returns or payment (the `search_documents` tool).
15. `app/retrieval/embeddings.py` turns that search into a vector.
16. `app/core/plain_text.py` removes markdown from the model's reply.
17. `app/agent/guards.py` refuses a reply with a number nobody gave the bot, or one that
    repeats its instructions.
18. `app/agent/results.py` holds the outcome: the reply, its kind (normal, handoff or error)
    and what it was built from.
19. `app/services/inquiries.py` records the question for the team when the model could not
    answer it and promised to come back.
20. `app/retrieval/sources.py` stores what the reply was built from, for the dashboard.
21. `app/core/db.py` gives every step above its database connection, one transaction at a
    time.

`app/api/chat.py` then returns the reply and the ids as JSON.

Steps 12 to 15 happen only when the model asks for a tool, and step 19 only when it raises an
inquiry. `app/core/tracing.py` records the turn in LangSmith when tracing is on.

## The dependency rule

An upper layer may import a lower one, never the reverse.

```mermaid
flowchart TD
    cli[cli<br/>admin commands] --> agent
    api[api<br/>HTTP routes] --> agent
    api --> ingestion[ingestion<br/>files to chunks]
    agent[agent<br/>model, tools, guards] --> services[services<br/>business rules and SQL]
    services --> retrieval[retrieval<br/>embeddings and search]
    ingestion --> retrieval
    retrieval --> core[core<br/>database, sign-in, limits, privacy]
```

An arrow also allows everything further down: `api` may import `services` or `core`
directly.

| layer | may import |
|---|---|
| `core` | `core` |
| `retrieval` | `core`, `retrieval` |
| `ingestion` | `core`, `retrieval`, `ingestion` |
| `services` | `core`, `retrieval`, `services` |
| `agent` | `core`, `retrieval`, `services`, `agent` |
| `api`, `cli` | everything below them, but not each other |

`tests/test_architecture.py` reads every import under `app/` and fails when one breaks this
table.

One place needs care: a service sometimes needs the model, and it may not import the agent.
The caller gives it the model call instead. `app/agent/admin_reply.py` passes it to
`app/services/admin_answers.py`, which writes the team's answer to each waiting customer.

Why it is built this way: [decisions](decisions/README.md).
