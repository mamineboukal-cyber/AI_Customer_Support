"""LLM_PROVIDER, LLM_MODEL, LLM_API_KEY and LLM_BASE_URL (app/agent/llm.py): the
defaults are Gemini as before, a wrong setting fails at the first model call with a
clear message, never at import time, and a key never appears in a message."""
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest

import app.agent.respond as rag
from app.agent import llm, results
from app.agent.providers import gemini, openai_compat
from app.services.settings import SETTINGS, STORE_KEYS

ROOT = Path(__file__).parents[2]
SECRET = "sk-very-secret-value-123"
VARIABLES = ("LLM_PROVIDER", "LLM_MODEL", "LLM_API_KEY", "LLM_BASE_URL", "GEMINI_API_KEY")


def settings(**env):
    return llm.llm_settings({k: v for k, v in env.items() if v is not None})


@pytest.fixture
def env(monkeypatch):
    """A clean environment for the LLM variables; returns a setter."""
    for name in VARIABLES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(llm, "_provider", None)

    def set_env(**values):
        for name, value in values.items():
            monkeypatch.setenv(name, value)

    return set_env


# ------------------------------------------------------------- the settings

def test_only_gemini_api_key_set_is_the_old_behavior():
    s = settings(GEMINI_API_KEY=SECRET)
    assert (s.provider, s.model, s.api_key, s.base_url) == (
        "gemini", "gemini-3.5-flash-lite", SECRET, None)


def test_llm_api_key_wins_over_gemini_api_key():
    assert settings(LLM_API_KEY="new", GEMINI_API_KEY="old").api_key == "new"


def test_llm_model_is_used_for_gemini_too():
    assert settings(GEMINI_API_KEY="k", LLM_MODEL="gemini-pro-x").model == "gemini-pro-x"


def test_an_openai_compatible_provider():
    s = settings(LLM_PROVIDER="OpenAI", LLM_API_KEY="k", LLM_MODEL="llama-3.3-70b-versatile",
                 LLM_BASE_URL=" https://api.groq.com/openai/v1 ")
    assert (s.provider, s.model, s.base_url) == (
        "openai", "llama-3.3-70b-versatile", "https://api.groq.com/openai/v1")


def test_openai_without_base_url_is_openai_itself():
    assert settings(LLM_PROVIDER="openai", LLM_API_KEY="k", LLM_MODEL="gpt-x").base_url is None


@pytest.mark.parametrize("env, message", [
    ({"LLM_PROVIDER": "bard"}, "LLM_PROVIDER must be one of gemini, openai, not 'bard'"),
    ({}, "No API key for Gemini: set LLM_API_KEY or GEMINI_API_KEY"),
    ({"LLM_PROVIDER": "openai", "LLM_MODEL": "gpt-x"}, "No API key: set LLM_API_KEY"),
    ({"LLM_PROVIDER": "openai", "GEMINI_API_KEY": SECRET, "LLM_MODEL": "gpt-x"},
     "No API key: set LLM_API_KEY"),  # a Gemini key is never sent to another provider
    ({"LLM_PROVIDER": "openai", "LLM_API_KEY": SECRET}, "LLM_MODEL is required with LLM_PROVIDER=openai"),
    ({"GEMINI_API_KEY": SECRET, "LLM_BASE_URL": "http://localhost:11434/v1"},
     "LLM_BASE_URL is only used with LLM_PROVIDER=openai"),
])
def test_a_wrong_setting_is_a_clear_config_error(env, message):
    with pytest.raises(llm.ConfigError, match=message) as raised:
        llm.llm_settings(env)
    assert isinstance(raised.value, llm.Fatal)  # never retried


def test_no_message_or_repr_shows_the_key():
    for env in ({"LLM_PROVIDER": "bard", "LLM_API_KEY": SECRET},
                {"LLM_PROVIDER": "openai", "LLM_API_KEY": SECRET}):
        with pytest.raises(llm.ConfigError) as raised:
            llm.llm_settings(env)
        assert SECRET not in str(raised.value)
    assert SECRET not in repr(settings(GEMINI_API_KEY=SECRET))
    assert "api_key=set" in repr(settings(GEMINI_API_KEY=SECRET))


# ------------------------------------------------------------- the provider

def test_gemini_is_built_with_the_key(env, monkeypatch):
    made = []
    monkeypatch.setattr(gemini, "GeminiProvider", lambda api_key: made.append(api_key) or "gemini")
    env(GEMINI_API_KEY="k1")
    assert llm.get_provider() == "gemini"
    assert made == ["k1"]


def test_openai_compatible_is_built_with_key_and_base_url(env, monkeypatch):
    made = []
    monkeypatch.setattr(openai_compat, "OpenAICompatibleProvider",
                        lambda api_key, base_url: made.append((api_key, base_url)) or "openai")
    env(LLM_PROVIDER="openai", LLM_API_KEY="k", LLM_MODEL="m",
        LLM_BASE_URL="http://localhost:11434/v1")
    assert llm.get_provider() == "openai"
    assert made == [("k", "http://localhost:11434/v1")]


def test_the_provider_is_built_once_and_again_when_the_settings_change(env, monkeypatch):
    made = []
    monkeypatch.setattr(gemini, "GeminiProvider", lambda api_key: made.append(api_key) or object())
    env(GEMINI_API_KEY="k1")
    first = llm.get_provider()
    assert llm.get_provider() is first
    env(GEMINI_API_KEY="k2")
    assert llm.get_provider() is not first
    assert made == ["k1", "k2"]


def test_a_wrong_setting_fails_at_the_first_call_not_at_import():
    """Importing the agent with a wrong provider and no key works; only a call fails."""
    env = {k: v for k, v in os.environ.items() if k not in VARIABLES}
    env.update(LLM_PROVIDER="bard", PYTHONPATH=str(ROOT))
    code = ("import app.agent.respond, app.agent.llm as llm\n"
            "try:\n    llm.get_provider()\nexcept llm.ConfigError as e:\n    print('first call:', e)\n")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env,
                         capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stderr
    assert "first call: LLM_PROVIDER must be one of gemini, openai" in out.stdout


def test_respond_with_a_wrong_setting_gives_the_error_text_without_the_key(env, monkeypatch, caplog):
    monkeypatch.setattr(rag, "store_facts", lambda: {k: SETTINGS[k].default for k in STORE_KEYS})
    monkeypatch.setattr(rag, "ui_text", lambda key: SETTINGS[key].default)
    monkeypatch.setattr(results, "ui_text", lambda key: SETTINGS[key].default)
    env(LLM_PROVIDER="openai", LLM_API_KEY=SECRET)  # no LLM_MODEL

    with caplog.at_level(logging.ERROR):
        result = rag.respond("hello")

    assert (result.kind, result.reply) == ("error", SETTINGS["error_message"].default)
    assert "LLM_MODEL is required" in caplog.text
    assert SECRET not in caplog.text
