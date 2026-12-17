"""Admin sign-in: one admin account from .env, and a signed token for every admin route.

The usual FastAPI setup (OAuth2 password flow with a JWT bearer token):

- POST /admin/login takes a form with username and password, compares them with
  ADMIN_USERNAME and ADMIN_PASSWORD (constant-time compare), and returns
  {"access_token": ..., "token_type": "bearer"}.
- Every other /admin route depends on require_admin: the request must carry
  "Authorization: Bearer <token>", a JWT signed with ADMIN_SECRET_KEY (HS256) that has
  not expired (ADMIN_TOKEN_HOURS, 8 by default). Anything else is a 401.

The token says who signed in and until when; nothing is stored on the server, so a
restart does not sign anyone out, and changing ADMIN_SECRET_KEY signs everyone out.

Fail closed: when ADMIN_PASSWORD or ADMIN_SECRET_KEY is empty, nobody can sign in and
every admin route answers 503, so a forgotten .env never leaves the dashboard open.
The login route has its own rate limit (LOGIN_RATE_LIMIT) against password guessing.
"""
import hmac
import os
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm

from app.core.limits import LOGIN_RATE_LIMIT, limiter

ALGORITHM = "HS256"
MIN_SECRET_LENGTH = 32

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/admin/login", auto_error=False)
router = APIRouter()

NOT_CONFIGURED = (
    "admin sign-in is not set up: set ADMIN_USERNAME, ADMIN_PASSWORD and ADMIN_SECRET_KEY "
    "in .env"
)


def _config():
    """(username, password, secret key, token lifetime), read on every call so tests and
    a changed .env apply at once. None when sign-in is not set up."""
    username = os.getenv("ADMIN_USERNAME") or "admin"
    password = os.getenv("ADMIN_PASSWORD") or ""
    secret = os.getenv("ADMIN_SECRET_KEY") or ""
    if not password or len(secret) < MIN_SECRET_LENGTH:
        return None
    hours = float(os.getenv("ADMIN_TOKEN_HOURS") or 8)
    return username, password, secret, timedelta(hours=hours)


def _same(given, expected):
    return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


def create_token(username, secret, lifetime, now=None):
    now = now or datetime.now(UTC)
    payload = {"sub": username, "iat": now, "exp": now + lifetime}
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def _unauthorized(detail):
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


@router.post("/login")
@limiter.limit(LOGIN_RATE_LIMIT)
def login(request: Request, form: OAuth2PasswordRequestForm = Depends()):  # noqa: B008
    config = _config()
    if config is None:
        raise HTTPException(503, NOT_CONFIGURED)
    username, password, secret, lifetime = config
    # both compared every time: the answer takes as long for a wrong name
    name_ok = _same(form.username, username)
    password_ok = _same(form.password, password)
    if not (name_ok and password_ok):
        raise _unauthorized("wrong username or password")
    return {"access_token": create_token(username, secret, lifetime), "token_type": "bearer"}


def require_admin(token: str | None = Depends(oauth2_scheme)):  # noqa: B008
    """The signed-in admin's name, or a 401 (503 when sign-in is not set up)."""
    config = _config()
    if config is None:
        raise HTTPException(503, NOT_CONFIGURED)
    username, _, secret, _ = config
    if not token:
        raise _unauthorized("sign in first")
    try:
        payload = jwt.decode(token, secret, algorithms=[ALGORITHM],
                             options={"require": ["exp", "sub"]})
    except jwt.ExpiredSignatureError:
        raise _unauthorized("your session has expired: sign in again") from None
    except jwt.InvalidTokenError:
        raise _unauthorized("invalid token: sign in again") from None
    if payload["sub"] != username:
        raise _unauthorized("invalid token: sign in again")
    return username
