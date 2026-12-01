import logging
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import settings

log = logging.getLogger("geosafe.db")
pool: ConnectionPool | None = None


def wait_for_database() -> None:
    for attempt in range(1, 41):
        try:
            with psycopg.connect(settings.database_url, connect_timeout=3) as conn:
                count = conn.execute("SELECT COUNT(*) FROM sensors").fetchone()[0]
            log.info("PostGIS prêt, %s capteurs", count)
            return
        except Exception as exc:
            log.warning("Base pas prête (essai %s) : %s", attempt, exc.__class__.__name__)
            import time

            time.sleep(2)
    raise RuntimeError("PostgreSQL/PostGIS indisponible")


def open_pool() -> None:
    global pool
    wait_for_database()
    pool = ConnectionPool(
        settings.database_url,
        min_size=1,
        max_size=8,
        kwargs={"row_factory": dict_row},
        open=True,
        timeout=30,
    )
    pool.wait(timeout=30)


def close_pool() -> None:
    global pool
    if pool is not None:
        pool.close()
        pool = None


@contextmanager
def connection():
    if pool is None:
        raise RuntimeError("Le pool PostgreSQL n'est pas ouvert")
    with pool.connection() as conn:
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
