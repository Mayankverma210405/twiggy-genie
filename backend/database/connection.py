import atexit
import logging
import os
import time

from contextlib import contextmanager
from functools import wraps
from pathlib import Path

from dotenv import load_dotenv
from psycopg import OperationalError
from psycopg_pool import ConnectionPool


# Locate project root and load credentials
ROOT = Path(__file__).resolve().parents[2]

load_dotenv(ROOT / ".env")


# Configure logging
log = logging.getLogger("uvicorn.error")


# Create one shared connection pool per Python process
pool = ConnectionPool(

    conninfo=os.environ["DATABASE_URL"],

    # Allow the pool to release idle connections
    min_size=0,

    # Limit simultaneous database connections
    max_size=4,

    # Release excess idle connections after 60 seconds
    max_idle=60,

    # Maximum wait for an available connection
    timeout=10,

    open=True,

    kwargs={
        "connect_timeout": 6,
        "autocommit": False
    },

    # Check connections before handing them to callers
    check=ConnectionPool.check_connection
)


# Close pool when the Python process exits
atexit.register(pool.close)


# Distinguish a broken connection from other database errors
class LostConnection(OperationalError):

    def __init__(self, during_commit):

        self.during_commit = during_commit

        super().__init__("Database connection lost")


# Borrow a connection from the shared pool
@contextmanager
def get_connection():

    conn = None

    during_commit = False

    try:

        with pool.connection() as conn:

            yield conn

            # Psycopg commits when leaving this block
            during_commit = True

    except OperationalError as exc:

        # Preserve unrelated database errors
        if conn is None or not conn.broken:
            raise

        raise LostConnection(during_commit) from exc


# Retry eligible operations once after a broken connection
def retry_disconnect(*, read_only):

    def decorate(fn):

        @wraps(fn)
        def run(*args, **kwargs):

            try:
                return fn(*args, **kwargs)

            except LostConnection as exc:

                # Never blindly replay a write when its
                # commit outcome is uncertain
                if exc.during_commit and not read_only:

                    log.error(
                        "%s: unknown commit outcome, no retry",
                        fn.__name__
                    )

                    raise

                log.warning(
                    "%s: lost connection, retrying once",
                    fn.__name__
                )

                time.sleep(0.25)

                return fn(*args, **kwargs)

        return run

    return decorate
