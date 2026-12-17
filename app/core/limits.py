"""Rate limits (slowapi), counted per client IP address.

- /chat: CHAT_RATE_LIMIT, "20/minute" by default. Every message costs one or more
  Gemini calls, so without a limit one client could spend the whole API quota.
- PUT /chat/{session}/messages/{id}/rating: RATING_RATE_LIMIT, "30/minute" by default
  (no model call, but every rating is a database write).
- /admin/login: LOGIN_RATE_LIMIT, "5/minute" by default, against password guessing.

The syntax is the limits library's ("20/minute", "100/hour", "5/minute;50/day").
RATE_LIMIT_ENABLED=0 turns every limit off. Counts are kept in memory: right for one
API process (this app's setup); several processes would need a shared store (Redis,
RATE_LIMIT_STORAGE such as "redis://localhost:6379").

Behind the nginx containers the client's address comes from X-Forwarded-For, which
uvicorn reads when started with --proxy-headers (see the Dockerfile).
"""
import os

from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

CHAT_RATE_LIMIT = os.getenv("CHAT_RATE_LIMIT") or "20/minute"
LOGIN_RATE_LIMIT = os.getenv("LOGIN_RATE_LIMIT") or "5/minute"
RATING_RATE_LIMIT = os.getenv("RATING_RATE_LIMIT") or "30/minute"

limiter = Limiter(
    key_func=get_remote_address,
    enabled=(os.getenv("RATE_LIMIT_ENABLED") or "1") != "0",
    storage_uri=os.getenv("RATE_LIMIT_STORAGE") or "memory://",
)

TOO_MANY = "too many requests: wait a minute and try again"


def rate_limit_exceeded(request: Request, exc: RateLimitExceeded):
    """429 with the usual {"detail": ...} body."""
    return JSONResponse({"detail": TOO_MANY}, status_code=429, headers={"Retry-After": "60"})
