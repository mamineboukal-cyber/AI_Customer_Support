"""The Gemini client and one model call with its retries and deadline."""
import logging
import os
import time
from contextvars import ContextVar

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from app.core.tracing import wrap_gemini

load_dotenv()

log = logging.getLogger(__name__)

RETRY_CODES = (503, 504)
MAX_ATTEMPTS = 3
RETRY_WAIT = (2, 4)
# 429 (rate limit) has its own schedule; Google's RetryInfo delay replaces the fixed
# wait for that attempt, capped so a request never hangs for long
RATE_LIMIT_ATTEMPTS = 3
RATE_LIMIT_WAITS = (2, 4)
RATE_LIMIT_MAX_WAIT = 20
DEFAULT_MODEL = "gemini-3.5-flash-lite"
# The longest a customer waits for one reply, all model calls and retries included.
# Checked before every model call and every retry wait; one call is itself cut at
# 15 s (get_client), so a reply never takes much more than this.
CHAT_DEADLINE_SECONDS = float(os.getenv("CHAT_DEADLINE_SECONDS") or 45)


def model_name():
    """The Gemini model: LLM_MODEL in .env, read on every call, or DEFAULT_MODEL."""
    return os.getenv("LLM_MODEL") or DEFAULT_MODEL


_client = None


def get_client():
    # created on first use, so importing this module needs no API key
    global _client
    if _client is None:
        _client = wrap_gemini(genai.Client(
            api_key=os.getenv("GEMINI_API_KEY"),
            http_options=types.HttpOptions(timeout=15000),
        ))
    return _client


def _text_content(role, text):
    return types.Content(role=role, parts=[types.Part(text=text)])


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


class DeadlineExceeded(Exception):
    """The reply took longer than CHAT_DEADLINE_SECONDS."""


# set by the agent node around its model call: a time.monotonic() value, or None
_DEADLINE = ContextVar("deadline", default=None)


def _generate(contents, generate_config):
    """One Gemini call with retries: 503/504 wait RETRY_WAIT, 429 waits
    RATE_LIMIT_WAITS or the delay Google asks for (capped). Used with the given
    config (the support agent's from support_config(), or the admin answer path's).
    Inside the agent, no retry wait goes past the reply's deadline: DeadlineExceeded."""
    deadline = _DEADLINE.get()
    server_tries = rate_tries = 0
    while True:
        try:
            return get_client().models.generate_content(
                model=model_name(),
                contents=contents,
                config=generate_config,
            )
        except errors.APIError as e:
            if e.code == 429:
                if rate_tries >= RATE_LIMIT_ATTEMPTS - 1:
                    raise
                wait = _retry_delay(e) or RATE_LIMIT_WAITS[rate_tries]
                wait = min(wait, RATE_LIMIT_MAX_WAIT)
                rate_tries += 1
            elif e.code in RETRY_CODES:
                if server_tries >= MAX_ATTEMPTS - 1:
                    raise
                wait = RETRY_WAIT[server_tries]
                server_tries += 1
            else:
                raise
            if deadline is not None and time.monotonic() + wait >= deadline:
                raise DeadlineExceeded from e
            log.warning("Gemini %s, retrying in %ss", e.code, wait)
            time.sleep(wait)
