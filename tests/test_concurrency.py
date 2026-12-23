"""Independent writers must preserve the invariants checked at commit."""
from concurrent.futures import ThreadPoolExecutor
import time

import psycopg
import pytest


@pytest.mark.parametrize("rule", ["rooms_per_booking", "rooms_per_type", "rates_per_type", "capacity"])
def test_concurrent_writes_preserve_inventory(fresh_db, rule):
    with psycopg.connect(fresh_db) as setup:
        typ = setup.execute("INSERT INTO room_type(type_name,bed_config,max_occupancy) VALUES(%s,'beds',3) RETURNING room_type_id", (rule,)).fetchone()[0]
        rooms = [setup.execute("INSERT INTO room(room_no,room_type_id) VALUES(%s,%s) RETURNING room_id", (f"T{typ}-{i}", typ)).fetchone()[0] for i in range(2)]
        setup.execute("INSERT INTO room_rate VALUES(%s,CURRENT_DATE-1,100),(%s,CURRENT_DATE,100)", (typ, typ))
        if rule in ("rooms_per_booking", "capacity"):
            booking = setup.execute("INSERT INTO reservation(guest_id,check_in_date,check_out_date,channel) VALUES(1,CURRENT_DATE+90,CURRENT_DATE+91,'Phone') RETURNING res_id").fetchone()[0]
            for room in rooms:
                setup.execute("INSERT INTO room_reservation(res_id,room_id,num_guests) VALUES(%s,%s,1)", (booking, room))

    if rule == "rooms_per_booking":
        sql = "DELETE FROM room_reservation WHERE res_id=%s AND room_id=%s"
        first, second = (sql, (booking, rooms[0])), (sql, (booking, rooms[1]))
        reason = "at least one room"
    elif rule == "rooms_per_type":
        sql = "DELETE FROM room WHERE room_id=%s"
        first, second = (sql, (rooms[0],)), (sql, (rooms[1],))
        reason = "at least one room"
    elif rule == "rates_per_type":
        sql = "DELETE FROM room_rate WHERE room_type_id=%s AND rate_start_date=CURRENT_DATE-%s"
        first, second = (sql, (typ, 0)), (sql, (typ, 1))
        reason = "at least one rate"
    else:
        first = ("UPDATE room_type SET max_occupancy=2 WHERE room_type_id=%s", (typ,))
        second = ("UPDATE room_reservation SET num_guests=3 WHERE res_id=%s AND room_id=%s", (booking, rooms[0]))
        reason = "at most 2"

    with psycopg.connect(fresh_db) as writer, psycopg.connect(fresh_db) as other:
        writer.execute(*first)
        def finish_second():
            with other.transaction():
                other.execute(*second)
        with ThreadPoolExecutor(max_workers=1) as pool:
            task = pool.submit(finish_second)
            try:
                deadline = time.monotonic() + 5
                while not writer.execute("SELECT pg_backend_pid()=ANY(pg_blocking_pids(%s))", (other.info.backend_pid,)).fetchone()[0]:
                    assert not task.done() and time.monotonic() < deadline, "Second writer never waited"
                    time.sleep(0.01)
            finally:
                writer.commit()
            with pytest.raises(psycopg.Error, match=reason):
                task.result(timeout=5)


@pytest.mark.parametrize("table", ["card_payment", "cash_payment", "transfer_payment"])
@pytest.mark.parametrize("operation", ["UPDATE", "DELETE"])
def test_saved_receipt_is_immutable(fresh_db, table, operation):
    sql = f"UPDATE {table} SET payment_id=payment_id" if operation == "UPDATE" else f"DELETE FROM {table}"
    with pytest.raises(psycopg.Error, match="cannot be changed or deleted"):
        with psycopg.connect(fresh_db) as conn:
            conn.execute(sql + f" WHERE payment_id=(SELECT min(payment_id) FROM {table})")

def test_last_rate_covering_booking_date_is_required(fresh_db):
    with psycopg.connect(fresh_db) as conn:
        with pytest.raises(psycopg.Error, match="covering each booking date"), conn.transaction():
            conn.execute("INSERT INTO room_rate VALUES(1,CURRENT_DATE+365,1200)")
            conn.execute("DELETE FROM room_rate WHERE room_type_id=1 AND rate_start_date<=CURRENT_DATE")
