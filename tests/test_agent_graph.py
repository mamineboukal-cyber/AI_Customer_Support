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
        ("agent", "tools"), ("agent", "check"), ("agent", "handoff"), ("agent", "__end__"),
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


def test_past_the_deadline_the_customer_gets_the_error_message(memory_db, monkeypatch):
    """A run that is still calling tools when CHAT_DEADLINE_SECONDS runs out stops
    before the next model call."""
    calls = []

    def generate(contents, config=None):
        calls.append(1)
        return SimpleNamespace(
            function_calls=[SimpleNamespace(name="search_documents", args={"query": "x"})],
            text=None,
            candidates=[SimpleNamespace(content=rag._text_content("model", "call"))],
        )

    clock = iter([0.0, 0.0, 100.0, 100.0, 100.0])
    monkeypatch.setattr(rag.time, "monotonic", lambda: next(clock, 100.0))
    monkeypatch.setattr(rag, "CHAT_DEADLINE_SECONDS", 45)
    monkeypatch.setattr(rag, "_generate", generate)
    monkeypatch.setattr(rag, "_run_search", lambda query: ("text", ["text"]))

    result = rag.respond("How much is the X1?")

    assert result.kind == "error"
    assert len(calls) == 1


def test_no_retry_wait_goes_past_the_deadline(monkeypatch):
    """A 503 whose wait would end after the deadline is not waited for."""
    from google.genai import errors

    def failing(**kwargs):
        raise errors.APIError(503, {"error": {"message": "busy"}})

    client = SimpleNamespace(models=SimpleNamespace(generate_content=failing))
    monkeypatch.setattr(rag, "get_client", lambda: client)
    slept = []
    monkeypatch.setattr(rag.time, "sleep", slept.append)
    monkeypatch.setattr(rag.time, "monotonic", lambda: 10.0)

    token = rag._DEADLINE.set(11.0)  # 1 s left, the first wait is 2 s
    try:
        try:
            rag._generate([], None)
        except rag.DeadlineExceeded:
            pass
        else:
            raise AssertionError("expected DeadlineExceeded")
    finally:
        rag._DEADLINE.reset(token)
    assert slept == []
