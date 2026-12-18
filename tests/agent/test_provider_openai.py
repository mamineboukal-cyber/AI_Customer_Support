"""The OpenAI-compatible adapter (app/agent/providers/openai_compat.py): the messages and
tools it sends, the tool-call round trip, and its errors mapped to the neutral ones so
the retries are the same as with Gemini. The SDK client is mocked: nothing leaves the
machine."""
import json
from types import SimpleNamespace

import httpx2
import openai
import pytest
from openai.types.chat import ChatCompletion

import app.agent.respond as rag
from app.agent import graph as graph_module
from app.agent import llm, prompts, results
from app.agent.providers import openai_compat
from app.agent.providers.openai_compat import OpenAICompatibleProvider
from app.agent.tools import TOOLS
from app.core.llm_types import GenerateOptions, Message, ToolCall
from app.services import admin_answers
from app.services.settings import SETTINGS, STORE_KEYS

STORE_FACTS = {k: SETTINGS[k].default for k in STORE_KEYS}


def completion(content=None, tool_calls=(), usage=(10, 3)):
    message = {"role": "assistant", "content": content}
    if tool_calls:
        message["tool_calls"] = [
            {"id": f"call_{i}", "type": "function",
             "function": {"name": name, "arguments": json.dumps(args)}}
            for i, (name, args) in enumerate(tool_calls)]
    return ChatCompletion.model_validate({
        "id": "chatcmpl-1", "object": "chat.completion", "created": 0, "model": "m",
        "choices": [{"index": 0, "message": message,
                     "finish_reason": "tool_calls" if tool_calls else "stop"}],
        "usage": {"prompt_tokens": usage[0], "completion_tokens": usage[1],
                  "total_tokens": sum(usage)},
    })


def status_error(cls, status, headers=None):
    request = httpx2.Request("POST", "https://llm.example.test/v1/chat/completions")
    response = httpx2.Response(status, headers=headers or {}, request=request)
    return cls(f"Error code: {status}", response=response, body=None)


@pytest.fixture
def client():
    """A mocked OpenAI SDK client: answers the queued outcomes, keeps the requests."""
    requests, queue = [], []

    def create(**kwargs):
        requests.append(kwargs)
        out = queue.pop(0)
        if isinstance(out, Exception):
            raise out
        return out

    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    return SimpleNamespace(client=fake, requests=requests, queue=queue)


@pytest.fixture
def provider(client):
    return OpenAICompatibleProvider(client=client.client)


# ------------------------------------------------------------- what is sent

def test_tools_become_function_tools_with_their_json_schema():
    tools = openai_compat.to_tools(TOOLS)
    assert [t["function"]["name"] for t in tools] == [
        "lookup_products", "search_documents", "raise_admin_inquiry", "transfer_to_human"]
    assert all(t["type"] == "function" for t in tools)
    assert tools[1]["function"]["parameters"] == TOOLS[1].parameters
    # a tool without arguments still sends an (empty) object schema
    assert tools[3]["function"]["parameters"] == {"type": "object", "properties": {}}


def test_messages_get_the_system_turn_first_and_tool_results_by_id():
    messages = [
        Message("user", "How much is the X1?"),
        Message("assistant", "", (ToolCall("search_documents", {"query": "X1"}, "call_7"),)),
        Message("tool", "Price: 499 MAD", tool_call_id="call_7", name="search_documents"),
        Message("assistant", "It is 499 MAD."),
    ]
    assert openai_compat.to_messages(messages, GenerateOptions(system="rules")) == [
        {"role": "system", "content": "rules"},
        {"role": "user", "content": "How much is the X1?"},
        {"role": "assistant", "content": None, "tool_calls": [{
            "id": "call_7", "type": "function",
            "function": {"name": "search_documents", "arguments": '{"query": "X1"}'}}]},
        {"role": "tool", "tool_call_id": "call_7", "content": "Price: 499 MAD"},
        {"role": "assistant", "content": "It is 499 MAD."},
    ]


def test_the_support_request(provider, client):
    client.queue.append(completion("Hello! How can I help?"))
    provider.generate("llama-3.3-70b-versatile", [Message("user", "hi")],
                      prompts.support_config(STORE_FACTS, "Zelli"))

    [request] = client.requests
    assert request["model"] == "llama-3.3-70b-versatile"
    assert request["messages"][0] == {
        "role": "system", "content": prompts.system_instructions(STORE_FACTS, "Zelli")}
    assert request["tools"] == openai_compat.to_tools(TOOLS)
    assert "response_format" not in request and "temperature" not in request


def test_the_admin_reply_asks_for_its_json_schema(provider, client):
    client.queue.append(completion('{"covered": true, "reply": "Yes."}'))
    out = provider.generate("m", [Message("user", "prompt")], admin_answers.REPLY_CONFIG)

    [request] = client.requests
    assert request["response_format"] == {"type": "json_schema", "json_schema": {
        "name": "reply", "schema": admin_answers.REPLY_CONFIG.json_schema}}
    # written out too, for servers that ignore response_format
    system = request["messages"][0]["content"]
    assert system.startswith(admin_answers.REPLY_INSTRUCTION)
    assert json.dumps(admin_answers.REPLY_CONFIG.json_schema) in system
    assert "tools" not in request
    assert json.loads(out.text) == {"covered": True, "reply": "Yes."}


# ------------------------------------------------------------- what comes back

def test_tool_calls_and_usage_come_back_neutral():
    out = openai_compat.from_response(
        completion(tool_calls=[("search_documents", {"query": "X1 price"})], usage=(120, 9)))
    assert out.tool_calls == (ToolCall("search_documents", {"query": "X1 price"}, "call_0"),)
    assert out.text is None
    assert out.usage == {"input_tokens": 120, "output_tokens": 9}


@pytest.mark.parametrize("arguments", ["not json", "[1, 2]", "", None])
def test_unusable_tool_arguments_become_empty(arguments):
    response = completion(tool_calls=[("search_documents", {})])
    response.choices[0].message.tool_calls[0].function.arguments = arguments
    assert openai_compat.from_response(response).tool_calls[0].args == {}


def test_a_tool_call_round_trip_through_respond(monkeypatch, provider, client):
    monkeypatch.setattr(llm, "get_provider", lambda: provider)
    monkeypatch.setenv("LLM_MODEL", "llama-3.3-70b-versatile")
    monkeypatch.setattr(graph_module, "_run_search", lambda query: ("Price: 499 MAD", ["Price: 499 MAD"]))
    monkeypatch.setattr(rag, "store_facts", lambda: dict(STORE_FACTS))
    monkeypatch.setattr(rag, "ui_text", lambda key: SETTINGS[key].default)
    monkeypatch.setattr(results, "ui_text", lambda key: SETTINGS[key].default)
    client.queue.extend([completion(tool_calls=[("search_documents", {"query": "X1 price"})]),
                         completion("The X1 costs 499 MAD.")])

    result = rag.respond("How much is the X1?")

    assert result.reply == "The X1 costs 499 MAD."
    assert result.contexts == ("Price: 499 MAD",)
    second = client.requests[1]["messages"]
    assert second[-2] == {"role": "assistant", "content": None, "tool_calls": [{
        "id": "call_0", "type": "function",
        "function": {"name": "search_documents", "arguments": '{"query": "X1 price"}'}}]}
    assert second[-1] == {"role": "tool", "tool_call_id": "call_0", "content": "Price: 499 MAD"}
    assert client.requests[1]["model"] == "llama-3.3-70b-versatile"


# ------------------------------------------------------------- errors and retries

@pytest.mark.parametrize("error, expected, status, retry_after", [
    (status_error(openai.RateLimitError, 429, {"retry-after": "7"}), llm.RateLimited, 429, 7),
    (status_error(openai.RateLimitError, 429), llm.RateLimited, 429, None),
    (status_error(openai.RateLimitError, 429, {"retry-after": "soon"}), llm.RateLimited, 429, None),
    (status_error(openai.InternalServerError, 503), llm.Transient, 503, None),
    (status_error(openai.InternalServerError, 504), llm.Transient, 504, None),
    (status_error(openai.InternalServerError, 500), llm.Fatal, 500, None),
    (status_error(openai.AuthenticationError, 401), llm.Fatal, 401, None),
    (status_error(openai.BadRequestError, 400), llm.Fatal, 400, None),
])
def test_sdk_errors_map_to_the_neutral_errors(provider, client, error, expected, status, retry_after):
    client.queue.append(error)
    with pytest.raises(expected) as raised:
        provider.generate("m", [Message("user", "hi")], GenerateOptions(system="rules"))
    assert type(raised.value) is expected
    assert raised.value.status == status and raised.value.__cause__ is error
    assert getattr(raised.value, "retry_after", None) == retry_after


@pytest.fixture
def retried(monkeypatch, provider, client):
    """_generate() around the OpenAI adapter, with time.sleep recorded."""
    sleeps = []
    monkeypatch.setattr(llm, "get_provider", lambda: provider)
    monkeypatch.setattr(llm.time, "sleep", sleeps.append)

    def run(*outcomes):
        client.queue.extend(outcomes)
        return llm._generate([Message("user", "hi")], GenerateOptions(system="rules"))

    return SimpleNamespace(run=run, sleeps=sleeps, requests=client.requests)


def test_the_same_429_schedule_as_gemini(retried):
    limited = status_error(openai.RateLimitError, 429)
    assert retried.run(limited, limited, completion("ok")).text == "ok"
    assert retried.sleeps == [2, 4] and len(retried.requests) == 3


def test_retry_after_replaces_the_wait_and_is_capped(retried):
    retried.run(status_error(openai.RateLimitError, 429, {"retry-after": "300"}), completion("ok"))
    assert retried.sleeps == [llm.RATE_LIMIT_MAX_WAIT]


def test_the_same_503_schedule_as_gemini(retried):
    busy = status_error(openai.InternalServerError, 503)
    with pytest.raises(llm.Transient):
        retried.run(busy, status_error(openai.InternalServerError, 504), busy)
    assert retried.sleeps == [2, 4] and len(retried.requests) == 3


def test_a_refusal_is_not_retried(retried):
    with pytest.raises(llm.Fatal):
        retried.run(status_error(openai.AuthenticationError, 401))
    assert retried.sleeps == [] and len(retried.requests) == 1


def test_no_retry_wait_goes_past_the_deadline(retried, monkeypatch):
    monkeypatch.setattr(llm.time, "monotonic", lambda: 10.0)
    token = llm._DEADLINE.set(11.0)  # 1 s left, the first wait is 2 s
    try:
        with pytest.raises(llm.DeadlineExceeded):
            retried.run(status_error(openai.InternalServerError, 503))
    finally:
        llm._DEADLINE.reset(token)
    assert retried.sleeps == []


# ------------------------------------------------------------- the client

def test_the_client_never_retries_itself_and_has_the_15_second_timeout(monkeypatch):
    made, wrapped = [], []
    monkeypatch.setattr(openai_compat.openai, "OpenAI",
                        lambda **kwargs: made.append(kwargs) or "client")
    monkeypatch.setattr(openai_compat, "wrap_openai", lambda c: wrapped.append(c) or c)

    OpenAICompatibleProvider(api_key="not-a-real-key", base_url="https://api.groq.com/openai/v1")

    assert made == [{"api_key": "not-a-real-key", "base_url": "https://api.groq.com/openai/v1",
                     "timeout": 15.0, "max_retries": 0}]
    assert wrapped == ["client"]
