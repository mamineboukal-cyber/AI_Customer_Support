"""What every provider adapter offers, and the neutral errors it raises.

An adapter turns the neutral request (app/core/llm_types.py) into one SDK call and the
SDK's answer back into an LLMResponse. It never retries: app/agent/llm.py decides what
to retry from these errors, the same way for every provider.
"""
from typing import Protocol

from app.core.llm_types import GenerateOptions, LLMResponse, Message


class LLMError(Exception):
    """A failed model call. `status` is the HTTP status when there was one."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class RateLimited(LLMError):
    """429: the provider asks us to slow down. `retry_after` is the wait in seconds it
    asked for, or None."""

    def __init__(self, message, status=429, retry_after=None):
        super().__init__(message, status)
        self.retry_after = retry_after


class Transient(LLMError):
    """The provider is busy or timed out on its side (503, 504): worth a retry."""


class Fatal(LLMError):
    """Any other refusal (bad request, bad key, unknown model): never retried."""


class ConfigError(Fatal):
    """LLM_PROVIDER, LLM_MODEL or the key is missing or wrong. Raised at the first model
    call, never at import time; the message never contains a key."""


class Provider(Protocol):
    label: str  # for the logs: "Gemini", "OpenAI-compatible"

    def generate(self, model: str, messages: list[Message],
                 options: GenerateOptions) -> LLMResponse: ...
