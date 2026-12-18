"""Google Gemini through google-genai: the default provider.

Sends exactly what the agent sent before providers existed: the same contents, the same
GenerateContentConfig (tools with automatic function calling off, or a JSON response
schema), the same 15 s HTTP timeout, and the model's own turns sent back unchanged.
"""
from google import genai
from google.genai import errors, types

from app.agent.providers.base import Fatal, RateLimited, Transient
from app.core.llm_types import LLMResponse, ToolCall
from app.core.tracing import wrap_gemini

# 503/504: Gemini is overloaded or timed out on its side; anything else is final
RETRY_CODES = (503, 504)
HTTP_TIMEOUT_MS = 15000

_TYPES = {
    "object": types.Type.OBJECT,
    "string": types.Type.STRING,
    "boolean": types.Type.BOOLEAN,
    "integer": types.Type.INTEGER,
    "number": types.Type.NUMBER,
    "array": types.Type.ARRAY,
}


def to_schema(schema):
    """A plain JSON schema (the subset the tools use) as a google-genai Schema. Only the
    keys present are set, so the result equals a hand-written types.Schema."""
    fields = {"type": _TYPES[schema["type"]]}
    if "description" in schema:
        fields["description"] = schema["description"]
    if "properties" in schema:
        fields["properties"] = {name: to_schema(sub) for name, sub in schema["properties"].items()}
    if "items" in schema:
        fields["items"] = to_schema(schema["items"])
    if "required" in schema:
        fields["required"] = list(schema["required"])
    return types.Schema(**fields)


def to_declaration(tool):
    if tool.parameters is None:
        return types.FunctionDeclaration(name=tool.name, description=tool.description)
    return types.FunctionDeclaration(name=tool.name, description=tool.description,
                                     parameters=to_schema(tool.parameters))


def to_config(options):
    """GenerateContentConfig for the options: tools (the tool loop is ours, so automatic
    function calling is off) or a JSON reply with its schema."""
    fields = {"system_instruction": options.system}
    if options.tools:
        fields["tools"] = [types.Tool(
            function_declarations=[to_declaration(t) for t in options.tools])]
        fields["automatic_function_calling"] = types.AutomaticFunctionCallingConfig(disable=True)
    if options.json_schema is not None:
        fields["response_mime_type"] = "application/json"
        fields["response_schema"] = to_schema(options.json_schema)
    if options.temperature is not None:
        fields["temperature"] = options.temperature
    return types.GenerateContentConfig(**fields)


def text_content(role, text):
    return types.Content(role=role, parts=[types.Part(text=text)])


def to_contents(messages):
    """The neutral messages as Gemini contents. The results of one batch of tool calls
    go together in one user turn, as Gemini expects."""
    contents = []
    in_results = False
    for m in messages:
        if m.role == "tool":
            part = types.Part.from_function_response(name=m.name, response={"result": m.text})
            if in_results:
                contents[-1].parts.append(part)
            else:
                contents.append(types.Content(role="user", parts=[part]))
            in_results = True
            continue
        in_results = False
        if m.role == "assistant" and isinstance(m.raw, types.Content):
            contents.append(m.raw)  # the model's turn exactly as it came back
        elif m.role == "assistant" and m.tool_calls:
            parts = [types.Part(text=m.text)] if m.text else []
            parts += [types.Part.from_function_call(name=c.name, args=c.args)
                      for c in m.tool_calls]
            contents.append(types.Content(role="model", parts=parts))
        else:
            contents.append(text_content("model" if m.role == "assistant" else "user", m.text))
    return contents


def _retry_delay(error):
    """Seconds from the RetryInfo entry of a 429 body ("retryDelay": "17s" or "1.5s"),
    or None when it is missing, malformed, zero or negative."""
    try:
        for detail in error.details["error"]["details"]:
            if str(detail.get("@type", "")).endswith("google.rpc.RetryInfo"):
                text = str(detail["retryDelay"]).strip()
                if not text.endswith("s"):
                    return None
                seconds = float(text[:-1])
                return seconds if 0 < seconds < float("inf") else None
    except (AttributeError, KeyError, TypeError, ValueError):
        pass
    return None


def from_response(response):
    calls = tuple(ToolCall(name=c.name, args=dict(c.args or {}), id=c.id)
                  for c in (response.function_calls or ()))
    usage = None
    meta = getattr(response, "usage_metadata", None)
    if meta is not None:
        usage = {"input_tokens": meta.prompt_token_count,
                 "output_tokens": meta.candidates_token_count}
    return LLMResponse(
        # .text is read only for a text answer (with tool calls the SDK warns about it)
        text=None if calls else response.text,
        tool_calls=calls,
        usage=usage,
        raw=response.candidates[0].content if response.candidates else None,
    )


class GeminiProvider:
    label = "Gemini"

    def __init__(self, api_key=None, client=None):
        self.client = client or wrap_gemini(genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=HTTP_TIMEOUT_MS),
        ))

    def generate(self, model, messages, options):
        try:
            response = self.client.models.generate_content(
                model=model,
                contents=to_contents(messages),
                config=to_config(options),
            )
        except errors.APIError as e:
            if e.code == 429:
                raise RateLimited(str(e), 429, _retry_delay(e)) from e
            if e.code in RETRY_CODES:
                raise Transient(str(e), e.code) from e
            raise Fatal(str(e), e.code) from e
        return from_response(response)
