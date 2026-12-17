"""Sources per answer (app/retrieval/sources.py, migration 0017): what the bot was given
before each reply is stored next to it and shown on the admin conversation page.
Throwaway test DB (conftest.py); no Gemini call, no embedding model."""
import hashlib
import re
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from google.genai import types

import app.agent.respond as rag
from app.agent import graph as graph_module
from app.agent import llm, results, tools
from app.main import app
from app.retrieval import search as search_module
from app.retrieval import sources as sources_module
from app.retrieval.embeddings import MODEL_NAME
from app.retrieval.sources import merge, save_sources, sources_by_message
from app.services.catalog import Product
from app.services.settings import SETTINGS, STORE_KEYS

client = TestClient(app)
STORE_FACTS = {k: SETTINGS[k].default for k in STORE_KEYS}
K1 = Product("K1", "Mechanical Keyboard K1", "keyboards", 699, 8, "black", 24, "RGB")


def fake_embed(text):
    vector = np.zeros(384)
    for word in re.findall(r"\w+", text.lower()):
        vector[int(hashlib.sha256(word.encode()).hexdigest(), 16) % 384] += 1.0
    norm = np.linalg.norm(vector)
    return vector / norm if norm else vector


def hit(chunk_id, text, score=0.03, similarity=0.8, name="Shipping"):
    return {"id": chunk_id, "text": text, "score": score, "similarity": similarity,
            "kind": "document", "name": name}


def call(name, **args):
    return SimpleNamespace(name=name, args=args)


@pytest.fixture
def model(monkeypatch):
    """model(turn, ...): a scripted model; a turn is a list of tool calls or the text."""
    def script(*turns):
        remaining = list(turns)

        def generate(contents, config=None):
            turn = remaining.pop(0)
            if isinstance(turn, str):
                return SimpleNamespace(function_calls=None, text=turn)
            content = types.Content(role="model", parts=[types.Part(text="(tool calls)")])
            return SimpleNamespace(function_calls=turn, text=None,
                                   candidates=[SimpleNamespace(content=content)])

        monkeypatch.setattr(llm, "_generate", generate)

    monkeypatch.setattr(rag, "store_facts", lambda: dict(STORE_FACTS))
    monkeypatch.setattr(rag, "ui_text", lambda key: SETTINGS[key].default)
    monkeypatch.setattr(results, "ui_text", lambda key: SETTINGS[key].default)
    return script


@pytest.fixture
def found(monkeypatch):
    """The knowledge base and the catalog the tools see, whatever the query."""
    monkeypatch.setattr(tools, "search_chunks", lambda query, limit=3: [
        hit(11, "Delivery to Tangier takes 2 to 3 business days.", 0.032, 0.74),
        hit(12, "Free shipping above 500 MAD.", 0.016, 0.41),
    ])
    monkeypatch.setattr(tools, "lookup_results",
                        lambda query: (K1.text(), [K1.text()], [K1]))


# ------------------------------------------------------------ search_chunks

@pytest.fixture
def kb(memory_db, monkeypatch):
    monkeypatch.setattr(search_module, "embed_query", fake_embed)
    memory_db.execute("TRUNCATE document_chunks, documents RESTART IDENTITY CASCADE")
    doc = memory_db.execute(
        "INSERT INTO documents (title, category, content, source_name, content_hash) "
        "VALUES ('Shipping policy', 'c', 'x', 'shipping', %s) RETURNING id", ("a" * 64,)
    ).fetchone()[0]
    memory_db.execute(
        "INSERT INTO document_chunks (document_id, content, chunk_index, embedding, "
        "embedding_model) VALUES (%s, %s, 0, %s, %s)",
        (doc, "Delivery to Tangier takes 2 to 3 business days.",
         fake_embed("Delivery to Tangier takes 2 to 3 business days."), MODEL_NAME),
    )
    ledger = memory_db.execute(
        "INSERT INTO unanswered_questions (question, normalized_question, status) "
        "VALUES ('loyalty program', 'loyalty program', 'pending') RETURNING id"
    ).fetchone()[0]
    memory_db.execute(
        "INSERT INTO document_chunks (unanswered_question_id, content, chunk_index, "
        "embedding, embedding_model) VALUES (%s, %s, 0, %s, %s)",
        (ledger, "Question: loyalty program\nAnswer: no loyalty program yet",
         fake_embed("loyalty program no loyalty program yet"), MODEL_NAME),
    )
    yield memory_db
    memory_db.execute("TRUNCATE document_chunks, documents RESTART IDENTITY CASCADE")


def test_search_chunks_names_the_document_and_the_saved_answer(kb):
    by_text = {h["text"][:8]: h for h in search_module.search_chunks("Tangier loyalty program", 5)}

    document, saved = by_text["Delivery"], by_text["Question"]
    assert (document["kind"], document["name"]) == ("document", "Shipping policy")
    assert (saved["kind"], saved["name"]) == ("saved_answer", "loyalty program")
    assert -1 <= document["similarity"] <= 1 and document["score"] > 0


def test_search_keeps_its_old_shape(kb):
    results = search_module.search("Tangier")
    assert results and all(isinstance(t, str) and isinstance(s, float) for t, s in results)


# ------------------------------------------------------------ respond() and merge()

def test_respond_returns_the_chunks_and_products_it_was_given(found, model):
    model([call("search_documents", query="delivery Tangier"),
           call("lookup_products", query="K1")],
          "Delivery to Tangier takes 2 to 3 business days, and the K1 costs 699 MAD.")

    result = rag.respond("Delivery to Tangier, and the K1 price?")

    assert [(s["kind"], s["name"]) for s in result.sources] == [
        ("document", "Shipping"), ("document", "Shipping"),
        ("product", "Mechanical Keyboard K1 (K1)"),
    ]
    first = result.sources[0]
    assert first["query"] == "delivery Tangier"
    assert (first["score"], first["similarity"]) == (0.032, 0.74)
    assert result.sources[2]["score"] is None and "699 MAD" in result.sources[2]["content"]


def test_a_chunk_found_twice_is_one_source_with_its_best_score():
    merged = merge([
        {"kind": "document", "name": "A", "content": "x", "chunk_id": 1, "score": 0.01,
         "similarity": 0.5},
        {"kind": "product", "name": "K1", "content": "p", "chunk_id": None, "score": None,
         "similarity": None},
        {"kind": "document", "name": "A", "content": "x", "chunk_id": 1, "score": 0.03,
         "similarity": 0.4},
    ])
    assert [(s["name"], s["score"], s["similarity"]) for s in merged] == [
        ("A", 0.03, 0.5), ("K1", None, None)]


def test_a_tool_that_returns_only_texts_still_works(model, monkeypatch):
    """An older _run_search (result, texts) is accepted: its texts become unnamed sources."""
    monkeypatch.setattr(graph_module, "_run_search", lambda query: ("Price: 499 MAD", ["Price: 499 MAD"]))
    model([call("search_documents", query="X1")], "It is 499 MAD.")

    result = rag.respond("X1 price?")

    assert result.reply == "It is 499 MAD."
    assert [(s["name"], s["content"]) for s in result.sources] == [("", "Price: 499 MAD")]


# ------------------------------------------------------------ stored with the reply

def _turn(text):
    return client.post("/chat", json={"message": text}).json()


def test_chat_stores_the_sources_with_the_reply(memory_db, found, model):
    model([call("search_documents", query="delivery Tangier")],
          "Delivery to Tangier takes 2 to 3 business days.")

    body = _turn("How long to Tangier?")

    rows = memory_db.execute(
        "SELECT message_id, position, kind, name, query, score, similarity, chunk_id "
        "FROM message_sources ORDER BY position"
    ).fetchall()
    assert rows == [
        (body["reply_message_id"], 0, "document", "Shipping", "delivery Tangier", 0.032, 0.74, 11),
        (body["reply_message_id"], 1, "document", "Shipping", "delivery Tangier", 0.016, 0.41, 12),
    ]


def test_the_admin_conversation_shows_the_sources_under_the_bot_reply(memory_db, found, model):
    model([call("lookup_products", query="K1")], "The K1 costs 699 MAD.")
    body = _turn("K1 price?")
    conversation_id = memory_db.execute("SELECT id FROM conversations").fetchone()[0]

    detail = client.get(f"/admin/conversations/{conversation_id}").json()

    question, reply = detail["messages"]
    assert question["sources"] == [] and question["rating"] is None
    assert reply["id"] == body["reply_message_id"]
    assert reply["sources"] == [{
        "kind": "product", "name": "Mechanical Keyboard K1 (K1)", "content": K1.text(),
        "query": "K1", "score": None, "similarity": None,
    }]


def test_a_handoff_or_error_reply_stores_no_sources(memory_db, found, model):
    model([call("search_documents", query="refund")], [call("transfer_to_human")])

    body = _turn("I want my money back now!")

    assert body["reply_kind"] == "handoff"
    assert memory_db.execute("SELECT count(*) FROM message_sources").fetchone()[0] == 0


def test_a_reply_is_saved_even_when_its_sources_cannot_be(memory_db, found, model, monkeypatch):
    def broken(conn, message_id, sources):
        conn.execute("SELECT 1 FROM no_such_table")

    monkeypatch.setattr(sources_module, "save_sources", broken)
    model([call("search_documents", query="Tangier")], "2 to 3 business days.")

    body = _turn("Tangier?")

    assert body["reply"] == "2 to 3 business days."
    assert memory_db.execute(
        "SELECT content FROM messages WHERE id = %s", (body["reply_message_id"],)
    ).fetchone() == ("2 to 3 business days.",)
    assert memory_db.execute("SELECT count(*) FROM message_sources").fetchone()[0] == 0


def test_long_texts_are_cut_and_sources_are_read_in_order(memory_db):
    conversation = memory_db.execute(
        "INSERT INTO conversations DEFAULT VALUES RETURNING id").fetchone()[0]
    message = memory_db.execute(
        "INSERT INTO messages (conversation_id, role, content, reply_kind) "
        "VALUES (%s, 'assistant', 'ok', 'normal') RETURNING id", (conversation,)
    ).fetchone()[0]
    long_text = "y" * (sources_module.CONTENT_MAX_CHARS + 50)
    sources = [
        {"kind": "document", "name": "B", "content": long_text, "chunk_id": 2},
        {"kind": "product", "name": "K1", "content": "p"},
        {"kind": "unknown", "name": "?", "content": "never stored"},
    ]
    save_sources(memory_db, message, sources)

    stored = sources_by_message(memory_db, [message])[message]
    assert [s["name"] for s in stored] == ["B", "K1"]
    assert len(stored[0]["content"]) == sources_module.CONTENT_MAX_CHARS


def test_deleting_a_conversation_deletes_its_sources(memory_db):
    conversation = memory_db.execute(
        "INSERT INTO conversations DEFAULT VALUES RETURNING id").fetchone()[0]
    message = memory_db.execute(
        "INSERT INTO messages (conversation_id, role, content, reply_kind) "
        "VALUES (%s, 'assistant', 'ok', 'normal') RETURNING id", (conversation,)
    ).fetchone()[0]
    save_sources(memory_db, message, [{"kind": "product", "name": "K1", "content": "p"}])

    memory_db.execute("DELETE FROM conversations WHERE id = %s", (conversation,))

    assert memory_db.execute("SELECT count(*) FROM message_sources").fetchone()[0] == 0
