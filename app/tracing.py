"""LangSmith tracing of the support bot: one trace per customer message, holding every
search (with the chunks found) and every Gemini call (with tokens and time).

Off unless .env sets LANGSMITH_TRACING=true and LANGSMITH_API_KEY (LANGSMITH_PROJECT
names the project). When off, `traceable` only calls the function and `wrap_gemini`
returns the client untouched: nothing leaves the machine, so tests and CI are unchanged.
"""
from langsmith import traceable, wrappers
from langsmith.utils import tracing_is_enabled

__all__ = ["as_documents", "chunk_documents", "traceable", "tracing_enabled", "wrap_gemini"]


def tracing_enabled():
    return bool(tracing_is_enabled())


def wrap_gemini(client):
    """The Gemini client, traced when tracing is on (each generate_content call becomes
    an LLM run with its tool calls and token counts)."""
    return wrappers.wrap_gemini(client, chat_name="gemini") if tracing_enabled() else client


def as_documents(results):
    """search() rows as LangSmith retriever output, so the trace shows each chunk with
    its score."""
    return [{"page_content": text, "type": "Document", "metadata": {"score": float(s)}}
            for text, s in results]


def chunk_documents(hits):
    """search_chunks() rows as LangSmith retriever output: each chunk with its score,
    its similarity and where it comes from."""
    return [{"page_content": h["text"], "type": "Document",
             "metadata": {"score": float(h["score"]), "similarity": h.get("similarity"),
                          "source": h.get("name"), "kind": h.get("kind"),
                          "chunk_id": h.get("id")}}
            for h in hits]
