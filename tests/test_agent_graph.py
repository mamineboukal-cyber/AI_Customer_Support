"""The LangGraph agent of respond() (app/rag/answer.py): its shape and its limits.
What each route does is tested through respond() in test_attacks.py, test_inquiries.py
and the others; here only the graph itself. No Gemini call."""
from types import SimpleNamespace

import app.rag.answer as rag


def test_the_graph_has_the_four_nodes_and_their_routes():
    graph = rag.agent_graph().get_graph()
    assert set(graph.nodes) == {"__start__", "agent", "tools", "check", "handoff", "__end__"}
    edges = {(e.source, e.target) for e in graph.edges}
    assert edges == {
        ("__start__", "agent"),
        ("agent", "tools"), ("agent", "check"), ("agent", "handoff"),
        ("tools", "agent"), ("tools", "handoff"), ("tools", "__end__"),
        ("check", "agent"), ("check", "__end__"),
        ("handoff", "__end__"),
    }


def test_the_step_limit_never_cuts_a_run_the_rules_allow(memory_db, monkeypatch):
    """MAX_TURNS - 1 tool turns, then a reply that fails the number check, then a
    correct reply: the longest run that still answers ends normally, not on the
    graph's recursion limit (which would be an error)."""
    turns = [SimpleNamespace(
        function_calls=[SimpleNamespace(name="search_documents", args={"query": f"q{i}"})],
        text=None,
        candidates=[SimpleNamespace(content=rag._text_content("model", f"call {i}"))],
    ) for i in range(rag.MAX_TURNS - 2)]
    turns += [SimpleNamespace(function_calls=None, text="It is 999 MAD.", candidates=[]),
              SimpleNamespace(function_calls=None, text="It is 499 MAD.", candidates=[])]
    monkeypatch.setattr(rag, "_generate", lambda contents, config: turns.pop(0))
    monkeypatch.setattr(rag, "_run_search", lambda query: ("Price: 499 MAD", ["Price: 499 MAD"]))

    result = rag.respond("How much is the X1?")

    assert (result.kind, result.reply) == ("normal", "It is 499 MAD.")


def test_the_model_name_comes_from_llm_model(monkeypatch):
    monkeypatch.delenv("LLM_MODEL", raising=False)
    assert rag.model_name() == rag.DEFAULT_MODEL
    monkeypatch.setenv("LLM_MODEL", "gemini-test-model")
    assert rag.model_name() == "gemini-test-model"
