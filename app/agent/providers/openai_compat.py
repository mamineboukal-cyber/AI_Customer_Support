"""Any OpenAI-compatible chat completions API through the `openai` SDK: OpenAI itself,
or another service at LLM_BASE_URL (Groq, OpenRouter, Mistral, Together, a local
Ollama, LM Studio or vLLM...).

The SDK's own retries are off (max_retries=0): app/agent/llm.py retries, with the same
rules for every provider.
"""
import json

import openai

from app.agent.providers.base import Fatal, RateLimited, Transient
from app.core.llm_types import LLMResponse, ToolCall
from app.core.tracing import wrap_openai

# the same statuses the Gemini adapter retries; anything else is final
RETRY_CODES = (503, 504)
HTTP_TIMEOUT_SECONDS = 15.0
_EMPTY_OBJECT = {"type": "object", "properties": {}}


def to_tools(tools):
    return [{"type": "function", "function": {
        "name": t.name,
        "description": t.description,
        "parameters": t.parameters if t.parameters is not None else _EMPTY_OBJECT,
    }} for t in tools]


def system_text(options):
    """The system message. With a JSON schema the schema is also written out, so a
    server that ignores response_format still knows the shape to answer in."""
    if options.json_schema is None:
        return options.system
    return (options.system + "\nAnswer with only a JSON object that matches this JSON "
            "schema, nothing before or after it:\n" + json.dumps(options.json_schema))


def to_messages(messages, options):
    out = [{"role": "system", "content": system_text(options)}]
    for m in messages:
        if m.role == "tool":
            out.append({"role": "tool", "tool_call_id": m.tool_call_id, "content": m.text})
        elif m.role == "assistant":
            turn = {"role": "assistant", "content": m.text or None}
            if m.tool_calls:
                turn["tool_calls"] = [{
                    "id": c.id,
                    "type": "function",
                    "function": {"name": c.name, "arguments": json.dumps(c.args)},
                } for c in m.tool_calls]
            out.append(turn)
        else:
            out.append({"role": "user", "content": m.text})
    return out


def _args(text):
    """A tool call's arguments: a JSON object, or {} when the model sent something else."""
    try:
        value = json.loads(text or "{}")
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def from_response(response):
    message = response.choices[0].message
    calls = tuple(ToolCall(name=c.function.name, args=_args(c.function.arguments), id=c.id)
                  for c in (message.tool_calls or ()))
    usage = None
    if response.usage is not None:
        usage = {"input_tokens": response.usage.prompt_tokens,
                 "output_tokens": response.usage.completion_tokens}
    return LLMResponse(text=message.content, tool_calls=calls, usage=usage)


def _retry_after(error):
    """The Retry-After header of a 429, in seconds, or None."""
    try:
        seconds = float(error.response.headers.get("retry-after"))
    except (AttributeError, TypeError, ValueError):
        return None
    return seconds if 0 < seconds < float("inf") else None


class OpenAICompatibleProvider:
    label = "OpenAI-compatible"

    def __init__(self, api_key=None, base_url=None, client=None):
        self.client = client or wrap_openai(openai.OpenAI(
            api_key=api_key,
            base_url=base_url or None,
            timeout=HTTP_TIMEOUT_SECONDS,
            max_retries=0,
        ))

    def generate(self, model, messages, options):
        request = {"model": model, "messages": to_messages(messages, options)}
        if options.tools:
            request["tools"] = to_tools(options.tools)
        if options.json_schema is not None:
            request["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "reply", "schema": options.json_schema}}
        if options.temperature is not None:
            request["temperature"] = options.temperature
        try:
            response = self.client.chat.completions.create(**request)
        except openai.RateLimitError as e:
            raise RateLimited(str(e), 429, _retry_after(e)) from e
        except openai.APIStatusError as e:
            if e.status_code in RETRY_CODES:
                raise Transient(str(e), e.status_code) from e
            raise Fatal(str(e), e.status_code) from e
        return from_response(response)
