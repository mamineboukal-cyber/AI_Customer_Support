"""Database connections for the app: one psycopg connection pool per database.

`connect()` is used exactly like `psycopg.connect()` was before: `with connect() as conn:`
gives a connection inside one transaction that commits at the end, or rolls back on an
exception. The difference is that the connection goes back to the pool instead of being
closed, so a chat turn no longer opens about six new connections to Postgres.

The connection settings are read from the environment on every call (tests point
DATABASE_NAME at their throwaway database), and each set of settings has its own pool.
Ingestion keeps its own plain connection (app/ingestion/ingest.py): it needs autocommit
and runs as a command line tool.
"""
import atexit
import logging
import os
import threading
from contextlib import contextmanager

import psycopg
from pgvector.psycopg import register_vector
from psycopg_pool import ConnectionPool

log = logging.getLogger(__name__)

POOL_MIN = int(os.getenv("DATABASE_POOL_MIN", "1"))
POOL_MAX = int(os.getenv("DATABASE_POOL_MAX", "10"))

_pools: dict[str, ConnectionPool] = {}
_lock = threading.Lock()


def conninfo() -> str:
    return psycopg.conninfo.make_conninfo(
        dbname=os.getenv("DATABASE_NAME"),
        user=os.getenv("DATABASE_USER"),
        password=os.getenv("DATABASE_PASSWORD"),
        host=os.getenv("DATABASE_HOST"),
        port=os.getenv("DATABASE_PORT"),
    )


def _configure(conn: psycopg.Connection) -> None:
    """Every new pooled connection can send and read vectors. Before the migrations
    have created the vector extension there is nothing to register."""
    try:
        register_vector(conn)
    except psycopg.ProgrammingError:
        log.warning("the vector extension is missing: run alembic upgrade head")
    conn.commit()


def _reset(conn: psycopg.Connection) -> None:
    """A connection goes back to the pool as it came out: transactional, read-write."""
    conn.autocommit = False
    conn.read_only = False


def pool() -> ConnectionPool:
    info = conninfo()
    with _lock:
        found = _pools.get(info)
        if found is None:
            found = ConnectionPool(
                info, min_size=POOL_MIN, max_size=POOL_MAX, configure=_configure,
                reset=_reset, open=True, name="polychat-ai",
            )
            _pools[info] = found
    return found


@contextmanager
def connect():
    """One transaction on a pooled connection (commit at the end, rollback on error)."""
    with pool().connection() as conn:
        yield conn


def close_pools() -> None:
    """Close every pool (app shutdown; tests after the schema was dropped and rebuilt,
    since a pooled connection remembers the old vector type)."""
    with _lock:
        pools = list(_pools.values())
        _pools.clear()
    for p in pools:
        p.close()


# command line tools (python -m app.services.catalog...) end without waiting on the pool's threads
atexit.register(close_pools)
