"""LangSmith tracing (app/core/tracing.py): off by default, so nothing is sent from tests or
CI; on, the Gemini client is wrapped. No network call: no trace is ever sent here."""
from types import SimpleNamespace

import pytest

from app.agent import tools
from app.core import tracing


@pytest.fixture
def tracing_off(monkeypatch):
    for name in ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING",
                 "LANGCHAIN_TRACING_V2"):
        monkeypatch.delenv(name, raising=False)


def test_tracing_is_off_unless_asked(tracing_off):
    assert tracing.tracing_enabled() is False


def test_off_the_gemini_client_is_left_untouched(tracing_off):
    client = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **kw: "reply"))
    before = client.models.generate_content

    assert tracing.wrap_gemini(client) is client
    assert client.models.generate_content is before


def test_on_the_gemini_client_is_wrapped(monkeypatch):
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    from google import genai

    client = genai.Client(api_key="not-a-real-key")
    before = client.models.generate_content

    tracing.wrap_gemini(client)

    assert client.models.generate_content is not before


def test_search_results_become_retriever_documents():
    docs = tracing.as_documents([("Price: 499 MAD", 0.21), ("Stock: 8", 0.3)])

    assert docs[0] == {"page_content": "Price: 499 MAD", "type": "Document",
                       "metadata": {"score": 0.21}}
    assert [d["page_content"] for d in docs] == ["Price: 499 MAD", "Stock: 8"]


def test_the_traced_search_still_returns_the_texts(tracing_off, monkeypatch):
    monkeypatch.setattr(tools, "search_chunks", lambda query, limit=3: [
        {"id": 7, "text": "Price: 499 MAD", "score": 0.2, "similarity": 0.8,
         "kind": "document", "name": "Products"}])

    block, texts, sources = tools._run_search("X1 price")

    assert texts == ["Price: 499 MAD"]
    assert "Price: 499 MAD" in block
    assert sources[0]["name"] == "Products" and sources[0]["chunk_id"] == 7


def test_chunk_documents_keep_where_each_chunk_comes_from():
    docs = tracing.chunk_documents([{"id": 3, "text": "Stock: 8", "score": 0.03,
                                     "similarity": 0.71, "kind": "saved_answer",
                                     "name": "loyalty program"}])

    assert docs == [{"page_content": "Stock: 8", "type": "Document",
                     "metadata": {"score": 0.03, "similarity": 0.71, "source": "loyalty program",
                                  "kind": "saved_answer", "chunk_id": 3}}]
