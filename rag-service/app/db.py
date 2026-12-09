"""Postgres access: one connection pool for the whole service.

The pool keeps a few open connections and lends them out per request (like HikariCP in Spring).
The tables belong to the backend's Flyway migrations; rag-service never creates or alters them.
"""

import logging
from contextlib import contextmanager
from typing import Iterator

from psycopg_pool import ConnectionPool

log = logging.getLogger(__name__)

CONNECT_TIMEOUT_S = 5
# A health check must answer quickly even when the database hangs.
PING_TIMEOUT_S = 2


class Database:
    def __init__(self, database_url: str, max_size: int):
        # open=False: nothing connects until open() is called at startup, so a test can build the app without a DB.
        self._pool = ConnectionPool(
            database_url,
            min_size=1,
            max_size=max_size,
            open=False,
            timeout=CONNECT_TIMEOUT_S,
            kwargs={"connect_timeout": CONNECT_TIMEOUT_S},
        )

    def open(self) -> None:
        # wait=False: the service starts even if the database is still booting; /health then reports db: error
        # until the pool can connect, instead of the whole service crashing.
        self._pool.open(wait=False)

    def close(self) -> None:
        self._pool.close()

    def ping(self) -> bool:
        """True if a pooled connection can run a trivial query within PING_TIMEOUT_S."""
        try:
            with self._pool.connection(timeout=PING_TIMEOUT_S) as conn:
                conn.execute("SELECT 1")
            return True
        except Exception as e:  # any failure means "not healthy"; the reason goes to the log, not the client
            log.warning("database ping failed", extra={"error": type(e).__name__})
            return False

    @contextmanager
    def connection(self) -> Iterator:
        """Borrow a pooled connection for one request; it goes back to the pool afterwards."""
        with self._pool.connection(timeout=CONNECT_TIMEOUT_S) as conn:
            yield conn
