"""A scripted model for the tests: no SDK, no network, no provider types.

    fake = install(monkeypatch, calls("search_documents", query="X1"), "It is 499 MAD.")

puts a FakeProvider behind llm.get_provider(), so the real _generate() (retries and
deadline included) runs around it. Each call returns the next turn:

- a str: a text answer
- an LLMResponse: returned as it is (see says() and calls())
- a list of ToolCall: those tool calls
- an Exception: raised (llm.RateLimited, llm.Transient... test the retries)
- a callable: called, then its result is used as above

With repeat_last=True the last turn answers every later call. fake.seen holds the
(messages, options) of every call, fake.options only the options.
"""
from app.agent import llm
from app.core.llm_types import LLMResponse, ToolCall


def says(text):
    """A model turn that answers with text."""
    return LLMResponse(text=text)


def call(name, **args):
    """One tool call."""
    return ToolCall(name=name, args=args, id=f"call-{name}")


def calls(name, **args):
    """A model turn that calls one tool."""
    return LLMResponse(tool_calls=(call(name, **args),))


def as_response(turn):
    if callable(turn) and not isinstance(turn, LLMResponse):
        turn = turn()
    if isinstance(turn, Exception):
        raise turn
    if isinstance(turn, LLMResponse):
        return turn
    if isinstance(turn, str):
        return says(turn)
    return LLMResponse(tool_calls=tuple(turn))


class FakeProvider:
    label = "Fake"

    def __init__(self, *turns, repeat_last=False):
        self.turns = list(turns)
        self.repeat_last = repeat_last
        self.seen = []
        self.options = []
        self.models = []

    def generate(self, model, messages, options):
        self.seen.append((list(messages), options))
        self.options.append(options)
        self.models.append(model)
        if self.repeat_last and len(self.turns) == 1:
            turn = self.turns[0]
        else:
            turn = self.turns.pop(0)
        return as_response(turn)


def install(monkeypatch, *turns, repeat_last=False):
    fake = FakeProvider(*turns, repeat_last=repeat_last)
    monkeypatch.setattr(llm, "get_provider", lambda: fake)
    return fake


def texts(messages):
    """The text of every turn the model was sent, tool results left out."""
    return [m.text for m in messages if m.text and m.role != "tool"]


def tool_results(messages):
    """The text of each tool result message."""
    return [m.text for m in messages if m.role == "tool"]
