# each test module gets its own throwaway database built from schema.sql and data.sql
# it connects like the app does through DATABASE_URL or the PG* variables
import os
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parents[1]


def base_conninfo():
    return os.environ.get("DATABASE_URL") or ""


def load(dsn, name):
    with psycopg.connect(dsn, autocommit=True) as c:
        c.execute((ROOT / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def fresh_db():
    base = base_conninfo()
    admin = make_conninfo(base, dbname="postgres")
    name = f"myriad_test_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    dsn = make_conninfo(base, dbname=name)
    try:
        load(dsn, "schema.sql")
        load(dsn, "data.sql")
        yield dsn
    finally:
        with psycopg.connect(admin, autocommit=True) as c:
            c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
