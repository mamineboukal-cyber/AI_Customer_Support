"""_generate() retries Gemini 429 (rate limit) and 503/504 exactly as before providers
existed: the real GeminiProvider maps the SDK's errors, the shared wrapper in llm.py
waits. The SDK client is mocked and time.sleep is patched: nothing waits and nothing
reaches Gemini."""
from types import SimpleNamespace

import pytest
from google.genai import errors

import app.agent.respond as rag
from app.agent import llm
from app.agent.providers.gemini import GeminiProvider
from app.services.settings import SETTINGS

ERROR_TEXT = SETTINGS["error_message"].default
OPTIONS = llm.GenerateOptions(system="rules")
OK = SimpleNamespace(function_calls=None, text="ok", candidates=[], usage_metadata=None)


def api_error(code, delay=None):
    body = {"error": {"code": code, "details": []}}
    if delay is not None:
        body["error"]["details"].append(
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay})
    return errors.APIError(code, body)


@pytest.fixture
def gemini(monkeypatch):
    """gemini(*outcomes): each call raises or returns the next outcome. Returns
    (calls, sleeps)."""
    calls, sleeps = [], []

    def install(*outcomes):
        queue = list(outcomes)

        def generate_content(**kwargs):
            calls.append(kwargs)
            outcome = queue.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
        provider = GeminiProvider(client=client)
        monkeypatch.setattr(llm, "get_provider", lambda: provider)
        return calls, sleeps

    monkeypatch.setattr(llm.time, "sleep", sleeps.append)
    return install


def test_429_then_success_waits_the_fixed_schedule(gemini):
    calls, sleeps = gemini(api_error(429), api_error(429), OK)
    assert llm._generate([], OPTIONS).text == "ok"
    assert sleeps == [2, 4] and len(calls) == 3


def test_retry_delay_from_the_error_replaces_the_fixed_wait(gemini):
    _, sleeps = gemini(api_error(429, "17s"), api_error(429, "1.5s"), OK)
    assert llm._generate([], OPTIONS).text == "ok"
    assert sleeps == [17, 1.5]


def test_retry_delay_is_capped(gemini):
    _, sleeps = gemini(api_error(429, "300s"), OK)
    llm._generate([], OPTIONS)
    assert sleeps == [llm.RATE_LIMIT_MAX_WAIT]


@pytest.mark.parametrize("delay", ["0s", "-3s", "soon", "", None, 5, "1.5m"])
def test_unusable_retry_delay_falls_back_to_the_fixed_wait(gemini, delay):
    _, sleeps = gemini(api_error(429, delay), OK)
    llm._generate([], OPTIONS)
    assert sleeps == [2]


def test_error_without_details_falls_back_to_the_fixed_wait(gemini):
    _, sleeps = gemini(errors.APIError(429, "plain text"), OK)
    llm._generate([], OPTIONS)
    assert sleeps == [2]


def test_gives_up_after_three_attempts(gemini):
    calls, sleeps = gemini(api_error(429), api_error(429), api_error(429))
    with pytest.raises(llm.RateLimited) as raised:
        llm._generate([], OPTIONS)
    assert len(calls) == 3 and sleeps == [2, 4]
    assert isinstance(raised.value.__cause__, errors.APIError)


def test_503_schedule_is_unchanged(gemini):
    calls, sleeps = gemini(api_error(503), api_error(504), api_error(503))
    with pytest.raises(llm.Transient):
        llm._generate([], OPTIONS)
    assert len(calls) == 3 and sleeps == [2, 4]


def test_other_codes_are_not_retried(gemini):
    calls, sleeps = gemini(api_error(400))
    with pytest.raises(llm.Fatal) as raised:
        llm._generate([], OPTIONS)
    assert len(calls) == 1 and sleeps == []
    assert raised.value.status == 400 and str(raised.value) == str(raised.value.__cause__)


def test_other_exceptions_are_not_retried(gemini):
    """A network timeout (the 15 s HTTP limit) is raised as it is, never retried."""
    calls, sleeps = gemini(TimeoutError("read timed out"))
    with pytest.raises(TimeoutError):
        llm._generate([], OPTIONS)
    assert len(calls) == 1 and sleeps == []


def test_the_retry_log_names_the_provider_and_the_code(gemini, caplog):
    gemini(api_error(503), OK)
    llm._generate([], OPTIONS)
    assert "Gemini 503, retrying in 2s" in caplog.text


def test_respond_returns_the_error_result_when_429_never_clears(memory_db, gemini):
    calls, sleeps = gemini(api_error(429), api_error(429), api_error(429))
    result = rag.respond("Is the K1 in stock?")
    assert (result.kind, result.reply) == ("error", ERROR_TEXT)
    assert sleeps == [2, 4] and len(calls) == 3
