import os
from contextlib import contextmanager

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

_pool = None


def conninfo():
    # DATABASE_URL if set otherwise libpq reads the usual PG* variables
    return os.environ.get("DATABASE_URL") or f"dbname={os.environ.get('PGDATABASE', 'myriad')}"


def pool():
    global _pool
    if _pool is None:
        _pool = ConnectionPool(
            conninfo(),
            min_size=1,
            max_size=int(os.environ.get("MYRIAD_POOL_SIZE", "10")),
            kwargs={"row_factory": dict_row},
            check=ConnectionPool.check_connection,  # drops dead connections after a db restart
            open=True,
        )
    return _pool


def close():
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def transaction():
    # commits at the end and rolls back on any error
    # the deferred rule checks in schema.sql fire at that commit
    with pool().connection() as conn:
        yield conn


def all_rows(sql, params=None):
    with transaction() as conn:
        return conn.execute(sql, params).fetchall()


def one_row(sql, params=None):
    with transaction() as conn:
        return conn.execute(sql, params).fetchone()
