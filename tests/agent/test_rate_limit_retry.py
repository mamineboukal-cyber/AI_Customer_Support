"""_generate() retries Gemini 429 (rate limit). The client is mocked and
time.sleep is patched: nothing waits and nothing reaches Gemini."""
from types import SimpleNamespace

import pytest
from google.genai import errors

import app.agent.respond as rag
from app.agent import llm
from app.services.settings import SETTINGS

ERROR_TEXT = SETTINGS["error_message"].default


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
        monkeypatch.setattr(llm, "get_client", lambda: client)
        return calls, sleeps

    monkeypatch.setattr(llm.time, "sleep", sleeps.append)
    return install


def test_429_then_success_waits_the_fixed_schedule(gemini):
    calls, sleeps = gemini(api_error(429), api_error(429), "ok")
    assert llm._generate([], None) == "ok"
    assert sleeps == [2, 4] and len(calls) == 3


def test_retry_delay_from_the_error_replaces_the_fixed_wait(gemini):
    _, sleeps = gemini(api_error(429, "17s"), api_error(429, "1.5s"), "ok")
    assert llm._generate([], None) == "ok"
    assert sleeps == [17, 1.5]


def test_retry_delay_is_capped(gemini):
    _, sleeps = gemini(api_error(429, "300s"), "ok")
    llm._generate([], None)
    assert sleeps == [llm.RATE_LIMIT_MAX_WAIT]


@pytest.mark.parametrize("delay", ["0s", "-3s", "soon", "", None, 5, "1.5m"])
def test_unusable_retry_delay_falls_back_to_the_fixed_wait(gemini, delay):
    _, sleeps = gemini(api_error(429, delay), "ok")
    llm._generate([], None)
    assert sleeps == [2]


def test_error_without_details_falls_back_to_the_fixed_wait(gemini):
    _, sleeps = gemini(errors.APIError(429, "plain text"), "ok")
    llm._generate([], None)
    assert sleeps == [2]


def test_gives_up_after_three_attempts(gemini):
    calls, sleeps = gemini(api_error(429), api_error(429), api_error(429))
    with pytest.raises(errors.APIError):
        llm._generate([], None)
    assert len(calls) == 3 and sleeps == [2, 4]


def test_503_schedule_is_unchanged(gemini):
    calls, sleeps = gemini(api_error(503), api_error(504), api_error(503))
    with pytest.raises(errors.APIError):
        llm._generate([], None)
    assert len(calls) == 3 and sleeps == [2, 4]


def test_other_codes_are_not_retried(gemini):
    calls, sleeps = gemini(api_error(400))
    with pytest.raises(errors.APIError):
        llm._generate([], None)
    assert len(calls) == 1 and sleeps == []


def test_respond_returns_the_error_result_when_429_never_clears(memory_db, gemini):
    calls, sleeps = gemini(api_error(429), api_error(429), api_error(429))
    result = rag.respond("Is the K1 in stock?")
    assert (result.kind, result.reply) == ("error", ERROR_TEXT)
    assert sleeps == [2, 4] and len(calls) == 3
