"""The provider-neutral shape of a model call: what is sent (messages, tools, options)
and what comes back. No SDK types here: each adapter in app/agent/providers/ converts
these to and from its own SDK.

In core, not in the agent, because a service (app/services/admin_answers.py) builds
its own request options and a service never imports the agent.
"""
from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass(frozen=True)
class ToolCall:
    """One tool the model asks to run. `id` pairs the call with its result (OpenAI
    needs it; Gemini usually leaves it None)."""
    name: str
    args: dict = field(default_factory=dict)
    id: str | None = None


@dataclass(frozen=True)
class Message:
    """One turn of the conversation sent to the model.

    - user: the customer's text (or a correction note from the guards)
    - assistant: the model's earlier text and/or tool calls
    - tool: the result of one tool call (`name` and `tool_call_id` say which)

    `raw` is the provider's own copy of an assistant turn, sent back unchanged by the
    adapter that produced it (Gemini needs its thought signatures returned as they
    came). Other adapters ignore it and rebuild the turn from text and tool_calls."""
    role: Literal["user", "assistant", "tool"]
    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None
    name: str | None = None
    raw: Any = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class ToolSpec:
    """A tool the model may call. `parameters` is a plain JSON schema (an object
    schema), or None for a tool without arguments."""
    name: str
    description: str
    parameters: dict | None = None


@dataclass(frozen=True)
class GenerateOptions:
    """Everything about a call except the messages. `json_schema`: the reply must be a
    JSON object matching it (no tools then)."""
    system: str
    tools: tuple[ToolSpec, ...] = ()
    json_schema: dict | None = None
    temperature: float | None = None


@dataclass(frozen=True)
class LLMResponse:
    """What the model answered: text, or tool calls (or both). `usage` holds the token
    counts when the provider reports them; `raw` is the assistant turn in the
    provider's own form (see Message.raw)."""
    text: str | None = None
    tool_calls: tuple[ToolCall, ...] = ()
    usage: dict | None = None
    raw: Any = field(default=None, compare=False, repr=False)

    def as_message(self):
        """This answer as the assistant turn to send back with the tool results."""
        return Message("assistant", self.text or "", tuple(self.tool_calls), raw=self.raw)
