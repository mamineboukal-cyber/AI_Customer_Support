"""The FastAPI app: logging, the rate limiter and the routers (app/api)."""
import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from slowapi.errors import RateLimitExceeded

from app.api.admin import router as admin_router
from app.api.chat import router as chat_router
from app.core.auth import require_admin
from app.core.auth import router as auth_router
from app.core.db import close_pools
from app.core.limits import limiter, rate_limit_exceeded

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(_app):
    yield
    close_pools()


app = FastAPI(title="PolyChat AI", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded)
# POST /admin/login is open; every other admin route needs the admin's token (app/core/auth.py)
app.include_router(auth_router, prefix="/admin")
app.include_router(admin_router, prefix="/admin", dependencies=[Depends(require_admin)])
app.include_router(chat_router)
