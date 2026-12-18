"""The Gemini adapter (app/agent/providers/gemini.py) sends exactly what the agent sent
before providers existed. The expected objects below are the hand-written google-genai
declarations and configs of the old code (tools.py, prompts.py, admin_answers.py),
copied here so the conversion is compared with them. The SDK client is mocked: nothing
reaches Gemini."""
from types import SimpleNamespace

import pytest
from google.genai import errors, types

import app.agent.respond as rag
from app.agent import graph as graph_module
from app.agent import llm, prompts, results
from app.agent.providers import gemini
from app.agent.tools import TOOLS
from app.core.llm_types import Message, ToolCall
from app.services import admin_answers
from app.services.settings import SETTINGS, STORE_KEYS

OLD_DECLARATIONS = [
    types.FunctionDeclaration(
        name="lookup_products",
        description=(
            "Look up MoroccoTech's product catalog. Returns the matching products with "
            "their price, stock, color, warranty and description, or, when nothing "
            "matches, the categories the store sells. Use 'all' for the whole catalog."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"query": types.Schema(
                type=types.Type.STRING,
                description=("A product name, code or kind in English, for example 'H2', "
                             "'mechanical keyboard', 'power bank' or 'all'."),
            )},
            required=["query"],
        ),
    ),
    types.FunctionDeclaration(
        name="search_documents",
        description=(
            "Search MoroccoTech's documents (products, prices, stock, colors, warranty, "
            "delivery, returns, payment, FAQ). Returns the most relevant text chunks."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"query": types.Schema(
                type=types.Type.STRING,
                description="A short, clear English search query about one topic.",
            )},
            required=["query"],
        ),
    ),
    types.FunctionDeclaration(
        name="raise_admin_inquiry",
        description=(
            "Ask the store's team to answer a question the documents do not answer: a "
            "detail that is not recorded about something we sell, or a topic the "
            "documents do not cover. We come back to the customer later."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"topic": types.Schema(
                type=types.Type.STRING,
                description=("A short English topic of what the customer wants to know, "
                             "for example 'loyalty program' or 'N3 battery capacity'."),
            )},
            required=["topic"],
        ),
    ),
    types.FunctionDeclaration(
        name="transfer_to_human",
        description=(
            "Hand the conversation to the store's support team: the bot stops answering "
            "and a person replies later. Use it only when the customer is angry, makes a "
            "complaint about an order or a product, or asks to talk to a person. Never "
            "for a message that is only off-topic."
        ),
    ),
]

STORE_FACTS = {k: SETTINGS[k].default for k in STORE_KEYS}


def function_call_response(name, **args):
    return types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(
        role="model", parts=[types.Part.from_function_call(name=name, args=args)]))])


def text_response(text):
    return types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(
        role="model", parts=[types.Part(text=text)]))])


@pytest.fixture
def client():
    """A mocked google-genai client: answers the queued responses, keeps the requests."""
    requests, queue = [], []

    def generate_content(**kwargs):
        requests.append(kwargs)
        out = queue.pop(0)
        if isinstance(out, Exception):
            raise out
        return out

    fake = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    return SimpleNamespace(client=fake, requests=requests, queue=queue)


# ------------------------------------------------------------- what is sent

def test_the_tools_convert_to_the_old_declarations():
    assert [gemini.to_declaration(t) for t in TOOLS] == OLD_DECLARATIONS


def test_the_support_options_convert_to_the_old_config():
    options = prompts.support_config(STORE_FACTS, "Zelli")
    old = types.GenerateContentConfig(
        system_instruction=prompts.system_instructions(STORE_FACTS, "Zelli"),
        tools=[types.Tool(function_declarations=OLD_DECLARATIONS)],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )
    assert gemini.to_config(options) == old


def test_the_admin_reply_options_convert_to_the_old_config():
    old = types.GenerateContentConfig(
        system_instruction=admin_answers.REPLY_INSTRUCTION,
        response_mime_type="application/json",
        response_schema=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "covered": types.Schema(type=types.Type.BOOLEAN),
                "reply": types.Schema(type=types.Type.STRING),
            },
            required=["covered", "reply"],
        ),
    )
    assert gemini.to_config(admin_answers.REPLY_CONFIG) == old


def test_text_turns_convert_like_the_old_contents():
    messages = [Message("user", "q1"), Message("assistant", "r1"), Message("user", "q2")]
    assert gemini.to_contents(messages) == [
        types.Content(role="user", parts=[types.Part(text="q1")]),
        types.Content(role="model", parts=[types.Part(text="r1")]),
        types.Content(role="user", parts=[types.Part(text="q2")]),
    ]


def test_the_results_of_one_tool_batch_go_in_one_user_turn():
    raw = types.Content(role="model", parts=[
        types.Part.from_function_call(name="search_documents", args={"query": "a"}),
        types.Part.from_function_call(name="lookup_products", args={"query": "b"})])
    messages = [
        Message("user", "q"),
        Message("assistant", "", (ToolCall("search_documents", {"query": "a"}),
                                  ToolCall("lookup_products", {"query": "b"})), raw=raw),
        Message("tool", "found a", name="search_documents"),
        Message("tool", "found b", name="lookup_products"),
    ]
    contents = gemini.to_contents(messages)
    assert contents[1] is raw  # the model's turn exactly as it came back
    assert contents[2] == types.Content(role="user", parts=[
        types.Part.from_function_response(name="search_documents", response={"result": "found a"}),
        types.Part.from_function_response(name="lookup_products", response={"result": "found b"}),
    ])
    assert len(contents) == 3


def test_an_assistant_turn_without_raw_is_rebuilt():
    """A turn from another provider (or a test) has no Gemini copy: rebuilt from its
    text and tool calls."""
    message = Message("assistant", "", (ToolCall("search_documents", {"query": "a"}),))
    assert gemini.to_contents([message]) == [types.Content(role="model", parts=[
        types.Part.from_function_call(name="search_documents", args={"query": "a"})])]


# ------------------------------------------------------------- what comes back

def test_a_function_call_becomes_a_tool_call_and_keeps_the_raw_turn():
    response = function_call_response("search_documents", query="X1 price")
    out = gemini.from_response(response)
    assert out.tool_calls == (ToolCall("search_documents", {"query": "X1 price"}),)
    assert out.text is None
    assert out.raw is response.candidates[0].content


def test_a_text_answer_and_its_token_counts():
    response = text_response("The X1 costs 499 MAD.")
    response.usage_metadata = types.GenerateContentResponseUsageMetadata(
        prompt_token_count=120, candidates_token_count=9)
    out = gemini.from_response(response)
    assert (out.text, out.tool_calls) == ("The X1 costs 499 MAD.", ())
    assert out.usage == {"input_tokens": 120, "output_tokens": 9}


def test_a_tool_call_round_trip_through_respond(monkeypatch, client):
    """search, then answer: the second request holds the model's own turn unchanged,
    then the search result as a function response, as before."""
    monkeypatch.setattr(llm, "get_provider", lambda: gemini.GeminiProvider(client=client.client))
    monkeypatch.setattr(graph_module, "_run_search", lambda query: ("Price: 499 MAD", ["Price: 499 MAD"]))
    monkeypatch.setattr(rag, "store_facts", lambda: dict(STORE_FACTS))
    monkeypatch.setattr(rag, "ui_text", lambda key: SETTINGS[key].default)
    monkeypatch.setattr(results, "ui_text", lambda key: SETTINGS[key].default)
    first = function_call_response("search_documents", query="X1 price")
    client.queue.extend([first, text_response("The X1 costs 499 MAD.")])

    result = rag.respond("How much is the X1?")

    assert result.reply == "The X1 costs 499 MAD."
    second = client.requests[1]
    assert second["model"] == llm.DEFAULT_MODEL
    assert second["contents"][0] == types.Content(role="user", parts=[types.Part(text="How much is the X1?")])
    assert second["contents"][1] is first.candidates[0].content
    assert second["contents"][2] == types.Content(role="user", parts=[
        types.Part.from_function_response(name="search_documents",
                                          response={"result": "Price: 499 MAD"})])
    assert second["config"].automatic_function_calling.disable is True


# ------------------------------------------------------------- errors

def api_error(code, delay=None):
    body = {"error": {"code": code, "details": []}}
    if delay is not None:
        body["error"]["details"].append(
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay})
    return errors.APIError(code, body)


@pytest.mark.parametrize("error, expected, status, retry_after", [
    (api_error(429, "17s"), llm.RateLimited, 429, 17),
    (api_error(429), llm.RateLimited, 429, None),
    (api_error(503), llm.Transient, 503, None),
    (api_error(504), llm.Transient, 504, None),
    (api_error(400), llm.Fatal, 400, None),
    (api_error(403), llm.Fatal, 403, None),
])
def test_sdk_errors_map_to_the_neutral_errors(client, error, expected, status, retry_after):
    client.queue.append(error)
    with pytest.raises(expected) as raised:
        gemini.GeminiProvider(client=client.client).generate(
            "m", [Message("user", "hi")], llm.GenerateOptions(system="rules"))
    assert type(raised.value) is expected
    assert raised.value.status == status and raised.value.__cause__ is error
    assert getattr(raised.value, "retry_after", None) == retry_after


def test_the_client_has_the_15_second_timeout_and_is_traced(monkeypatch):
    made, wrapped = [], []
    monkeypatch.setattr(gemini.genai, "Client", lambda **kwargs: made.append(kwargs) or "client")
    monkeypatch.setattr(gemini, "wrap_gemini", lambda c: wrapped.append(c) or c)

    provider = gemini.GeminiProvider(api_key="not-a-real-key")

    assert made == [{"api_key": "not-a-real-key",
                     "http_options": types.HttpOptions(timeout=15000)}]
    assert wrapped == ["client"] and provider.client == "client"
