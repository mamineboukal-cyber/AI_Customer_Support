"""The model call: which provider (from .env), and one call with its retries and deadline.

The provider is picked by LLM_PROVIDER (gemini, the default, or openai for any
OpenAI-compatible API). The retries are the same for every provider: each adapter maps
its SDK's errors to RateLimited, Transient or Fatal (app/agent/providers/base.py) and
_generate() decides what to wait for.
"""
import logging
import os
import time
from contextvars import ContextVar
from dataclasses import dataclass

from dotenv import load_dotenv

from app.agent.providers.base import ConfigError, Fatal, LLMError, RateLimited, Transient
from app.core.llm_types import GenerateOptions, LLMResponse, Message, ToolCall, ToolSpec

load_dotenv()

log = logging.getLogger(__name__)

__all__ = ["ConfigError", "DeadlineExceeded", "Fatal", "GenerateOptions", "LLMError",
           "LLMResponse", "Message", "RateLimited", "ToolCall", "ToolSpec", "Transient",
           "get_provider", "llm_settings", "model_name"]

MAX_ATTEMPTS = 3
RETRY_WAIT = (2, 4)
# 429 (rate limit) has its own schedule; the delay the provider asks for (Gemini's
# RetryInfo, a Retry-After header) replaces the fixed wait for that attempt, capped so a
# request never hangs for long
RATE_LIMIT_ATTEMPTS = 3
RATE_LIMIT_WAITS = (2, 4)
RATE_LIMIT_MAX_WAIT = 20
DEFAULT_PROVIDER = "gemini"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
PROVIDERS = ("gemini", "openai")
# The longest a customer waits for one reply, all model calls and retries included.
# Checked before every model call and every retry wait; one call is itself cut at
# 15 s (each adapter's HTTP timeout), so a reply never takes much more than this.
CHAT_DEADLINE_SECONDS = float(os.getenv("CHAT_DEADLINE_SECONDS") or 45)


@dataclass(frozen=True)
class LLMSettings:
    provider: str
    model: str
    api_key: str = ""
    base_url: str | None = None

    def __repr__(self):  # never show the key, even in a traceback or a log
        return (f"LLMSettings(provider={self.provider!r}, model={self.model!r}, "
                f"api_key={'set' if self.api_key else 'missing'}, base_url={self.base_url!r})")


def _env(env, name):
    return (env.get(name) or "").strip()


def llm_settings(env=None):
    """The model settings from .env, read on every call:

    - LLM_PROVIDER: gemini (default) or openai (any OpenAI-compatible API)
    - LLM_MODEL: the model; defaults to DEFAULT_MODEL for gemini, required otherwise
    - LLM_API_KEY: the key; for gemini GEMINI_API_KEY is used when it is empty
    - LLM_BASE_URL: the API address, openai only (empty: OpenAI's own)

    Raises ConfigError for an unknown provider or a missing key or model. The messages
    name the variables, never their values."""
    env = os.environ if env is None else env
    provider = (_env(env, "LLM_PROVIDER") or DEFAULT_PROVIDER).lower()
    if provider not in PROVIDERS:
        raise ConfigError(f"LLM_PROVIDER must be one of {', '.join(PROVIDERS)}, "
                          f"not {provider!r}. Any OpenAI-compatible API (Groq, OpenRouter, "
                          "Ollama...) uses openai with LLM_BASE_URL.")
    key = _env(env, "LLM_API_KEY")
    if provider == "gemini":
        key = key or _env(env, "GEMINI_API_KEY")
        if not key:
            raise ConfigError("No API key for Gemini: set LLM_API_KEY or GEMINI_API_KEY in .env.")
    elif not key:
        raise ConfigError("No API key: set LLM_API_KEY in .env (a local server such as "
                          "Ollama accepts any value, for example ollama).")
    model = _env(env, "LLM_MODEL") or (DEFAULT_MODEL if provider == "gemini" else "")
    if not model:
        raise ConfigError(f"LLM_MODEL is required with LLM_PROVIDER={provider}.")
    base_url = _env(env, "LLM_BASE_URL") or None
    if base_url and provider != "openai":
        raise ConfigError("LLM_BASE_URL is only used with LLM_PROVIDER=openai.")
    return LLMSettings(provider, model, key, base_url)


def model_name():
    """The model: LLM_MODEL in .env, read on every call, or DEFAULT_MODEL."""
    return os.getenv("LLM_MODEL") or DEFAULT_MODEL


_provider = None  # (settings, provider): rebuilt when the settings change


def get_provider():
    """The provider for the current settings, created on first use, so importing this
    module needs no API key and no SDK client."""
    global _provider
    settings = llm_settings()
    if _provider is None or _provider[0] != settings:
        if settings.provider == "gemini":
            from app.agent.providers.gemini import GeminiProvider
            provider = GeminiProvider(api_key=settings.api_key)
        else:
            from app.agent.providers.openai_compat import OpenAICompatibleProvider
            provider = OpenAICompatibleProvider(api_key=settings.api_key,
                                                base_url=settings.base_url)
        _provider = (settings, provider)
    return _provider[1]


class DeadlineExceeded(Exception):
    """The reply took longer than CHAT_DEADLINE_SECONDS."""


# set by the agent node around its model call: a time.monotonic() value, or None
_DEADLINE = ContextVar("deadline", default=None)


def _generate(messages, options):
    """One model call with retries: Transient (503/504) waits RETRY_WAIT, RateLimited
    (429) waits RATE_LIMIT_WAITS or the delay the provider asks for (capped). Fatal and
    any other error are raised at once. Used with the given options (the support
    agent's from support_config(), or the admin answer path's). Inside the agent, no
    retry wait goes past the reply's deadline: DeadlineExceeded."""
    deadline = _DEADLINE.get()
    provider = get_provider()
    # get_provider() has checked that a provider other than gemini names its model
    model = model_name()
    server_tries = rate_tries = 0
    while True:
        try:
            return provider.generate(model, messages, options)
        except RateLimited as e:
            if rate_tries >= RATE_LIMIT_ATTEMPTS - 1:
                raise
            wait = e.retry_after or RATE_LIMIT_WAITS[rate_tries]
            wait = min(wait, RATE_LIMIT_MAX_WAIT)
            rate_tries += 1
            error = e
        except Transient as e:
            if server_tries >= MAX_ATTEMPTS - 1:
                raise
            wait = RETRY_WAIT[server_tries]
            server_tries += 1
            error = e
        if deadline is not None and time.monotonic() + wait >= deadline:
            raise DeadlineExceeded from error
        log.warning("%s %s, retrying in %ss", provider.label, error.status, wait)
        time.sleep(wait)
