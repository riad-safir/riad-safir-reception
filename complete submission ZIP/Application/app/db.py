import os
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row


def connect():
    url = os.environ.get("DATABASE_URL")
    if url:
        return psycopg.connect(url, row_factory=dict_row)

    return psycopg.connect(
        host=os.environ.get("PGHOST", "/var/run/postgresql"),
        port=os.environ.get("PGPORT"),
        dbname=os.environ.get("PGDATABASE", "myriad"),
        user=os.environ.get("PGUSER") or os.environ.get("USER", "hajji"),
        password=os.environ.get("PGPASSWORD"),
        row_factory=dict_row,
    )


@contextmanager
def get_conn():
    conn = connect()
    try:
        conn.execute("SET search_path TO myriad, pg_catalog")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def fetch_all(sql, params=None):
    with get_conn() as conn:
        return conn.execute(sql, params).fetchall()


def fetch_one(sql, params=None, *, conn=None):
    if conn is not None:
        return conn.execute(sql, params).fetchone()
    with get_conn() as conn:
        return conn.execute(sql, params).fetchone()


def execute(sql, params=None, *, conn=None):
    if conn is not None:
        cur = conn.execute(sql, params)
        return cur.fetchall() if cur.description else []
    with get_conn() as conn:
        cur = conn.execute(sql, params)
        return cur.fetchall() if cur.description else []


def add_payment(res_id, amount_mad, payment_method, *, conn=None, **extra):
    currency = extra.get("currency_code") or "MAD"
    amount_in_currency = extra.get("amount_in_currency")
    if amount_in_currency in (None, ""):
        amount_in_currency = amount_mad if currency == "MAD" else None
    row = fetch_one(
        """
        SELECT add_payment(
            %s::integer,
            %s::numeric,
            %s::varchar,
            %s::varchar,
            %s::varchar,
            %s::varchar,
            %s::varchar,
            %s::varchar,
            %s::varchar,
            %s::varchar,
            %s::numeric
        ) AS payment_id
        """,
        (
            int(res_id),
            amount_mad,
            payment_method,
            extra.get("card_brand") or None,
            extra.get("card_last4") or None,
            extra.get("auth_code") or None,
            extra.get("receipt_no") or None,
            extra.get("bank_name") or None,
            extra.get("transfer_ref") or None,
            currency,
            amount_in_currency,
        ),
        conn=conn,
    )
    return row["payment_id"]


def create_reservation(
    guest_id,
    check_in_date,
    check_out_date,
    channel,
    room_ids,
    guest_counts,
    *,
    conn=None,
):
    row = fetch_one(
        "SELECT create_reservation(%s, %s::date, %s::date, %s, %s::int[], %s::int[]) AS res_id",
        (guest_id, check_in_date, check_out_date, channel, room_ids, guest_counts),
        conn=conn,
    )
    return row["res_id"]


def add_guest(
    first_name,
    last_name,
    email=None,
    phone=None,
    nationality=None,
    id_doc_number=None,
    *,
    conn=None,
):
    row = fetch_one(
        "SELECT add_guest(%s, %s, %s, %s, %s, %s) AS guest_id",
        (first_name, last_name, email, phone, nationality, id_doc_number),
        conn=conn,
    )
    return row["guest_id"]
