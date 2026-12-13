# MoroccoTech AI customer support

![CI](https://github.com/mamineboukal-cyber/AI_Customer_Support/actions/workflows/ci.yml/badge.svg)

An AI support agent for an online electronics store in Morocco. Customers write in
English, French, Arabic or Darija (in Arabic or Latin letters); the agent answers from
the store's own data, asks the team when the data has no answer, and hands angry
customers to a person. An admin dashboard lets the team answer, edit the knowledge base
and read weekly reports.

- **Agent**: a [LangGraph](https://langchain-ai.github.io/langgraph/) state machine
  around Gemini with four tools: product lookup (SQL), document search (hybrid RAG),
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

## Demo

https://github.com/user-attachments/assets/09c097ef-6bad-4d6d-bc8a-2aa16d50b644

*Chat with the Zelli assistant, the knowledge base, conversations, settings and the weekly reports, recorded end to end (3:11).*

Or run it yourself: `docker compose up --build` and the two pages below show it live.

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

    agent <-->|tool calls| gemini[(Gemini)]
    agent -->|lookup_products| products[(products)]
    agent -->|search_documents| hybrid{{Hybrid search<br/>vector + keywords, RRF}}
    hybrid --> chunks[(document_chunks<br/>pgvector HNSW + GIN)]
    agent -->|raise_admin_inquiry| inquiries[(inquiries)]
    agent -->|transfer_to_human| modes[(conversation mode)]

    dash -->|upload PDF| ingest[Chunk by headings<br/>embed MiniLM] --> chunks
