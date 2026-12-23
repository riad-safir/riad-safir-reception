# tries to break every business rule straight in postgres
# bad cases must be refused and good ones must go through
import threading

import psycopg
import pytest

BAD = {
    "R1 booking without guest": """
        INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel) VALUES (NULL, CURRENT_DATE+40, CURRENT_DATE+41, 'Phone')""",
    "R1 guest that does not exist": """
        INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel) VALUES (999, CURRENT_DATE+40, CURRENT_DATE+41, 'Phone');
        INSERT INTO room_reservation (res_id, room_id, num_guests) VALUES (currval('reservation_res_id_seq'), 3, 1)""",
    "R2 booking with no room": """
        INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel) VALUES (1, CURRENT_DATE+40, CURRENT_DATE+41, 'Phone')""",
    "R2 same room twice": """
        INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel) VALUES (1, CURRENT_DATE+40, CURRENT_DATE+41, 'Phone');
        INSERT INTO room_reservation (res_id, room_id, num_guests) VALUES (currval('reservation_res_id_seq'), 3, 1), (currval('reservation_res_id_seq'), 3, 1)""",
    "R2 remove last room of a booking": """
        DELETE FROM room_reservation WHERE res_id = (SELECT max(res_id) FROM reservation WHERE status='pending' AND channel='Email')""",
    "R3 room without type": "INSERT INTO room (room_no, room_type_id) VALUES ('999', NULL)",
    "R3 delete a room that has bookings": "DELETE FROM room WHERE room_no = '303'",
    "R3 delete a type that has rooms": "DELETE FROM room_type WHERE type_name = 'Twin Room'",
    "R3 new type with no room": "INSERT INTO room_type (type_name, bed_config, max_occupancy) VALUES ('Dorm', 'bunks', 6); INSERT INTO room_rate VALUES (currval('room_type_room_type_id_seq'), '2026-01-01', 300)",
    "R4 check-out before check-in": """
        INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel) VALUES (1, CURRENT_DATE+40, CURRENT_DATE+38, 'Phone')""",
    "R4 zero nights": """
        INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel) VALUES (1, CURRENT_DATE+40, CURRENT_DATE+40, 'Phone')""",
    "R5 double booking": """
        INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel, hold_until) VALUES (2, CURRENT_DATE+1, CURRENT_DATE+3, 'Website', now() + interval '10 minutes');
        INSERT INTO room_reservation (res_id, room_id, num_guests) VALUES (currval('reservation_res_id_seq'), (SELECT room_id FROM room WHERE room_no='101'), 1)""",
    "R5 confirm into a taken room": """
        INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel) VALUES (2, CURRENT_DATE+1, CURRENT_DATE+3, 'Phone');
        INSERT INTO room_reservation (res_id, room_id, num_guests) VALUES (currval('reservation_res_id_seq'), (SELECT room_id FROM room WHERE room_no='101'), 1);
        INSERT INTO payment (res_id, amount_mad, payment_method) VALUES (currval('reservation_res_id_seq'), 5000, 'CASH');
        INSERT INTO cash_payment VALUES (currval('payment_payment_id_seq'), 'MAD', 5000, 'R-TEST1');
        UPDATE reservation SET status='confirmed' WHERE res_id = currval('reservation_res_id_seq')""",
    "R6 negative rate": "INSERT INTO room_rate VALUES (1, '2027-01-01', -5)",
    "R6 wrong agreed price": """
        INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel) VALUES (1, CURRENT_DATE+40, CURRENT_DATE+41, 'Phone');
        INSERT INTO room_reservation (res_id, room_id, num_guests, agreed_rate_mad) VALUES (currval('reservation_res_id_seq'), 3, 1, 1.00)""",
    "R6 change an agreed price": "UPDATE room_reservation SET agreed_rate_mad = agreed_rate_mad + 1 WHERE res_id = (SELECT max(res_id) FROM reservation WHERE status='confirmed')",
    "R6 change booking date": "UPDATE reservation SET booking_date = booking_date - 1 WHERE res_id = 1",
    "R6 delete every rate of a type": "DELETE FROM room_rate WHERE room_type_id = 4",
    "R7 zero payment": "INSERT INTO payment (res_id, amount_mad, payment_method) VALUES (1, 0, 'CASH')",
    "R7 payment without booking": "INSERT INTO payment (res_id, amount_mad, payment_method) VALUES (NULL, 10, 'CASH')",
    "R7 delete a booking that has payments": "DELETE FROM reservation WHERE status = 'confirmed' AND res_id = (SELECT max(res_id) FROM reservation WHERE status='confirmed')",
    "R8 payment with no subtype": "INSERT INTO payment (res_id, amount_mad, payment_method) VALUES (1, 10, 'CASH')",
    "R8 subtype does not match method": "INSERT INTO payment (res_id, amount_mad, payment_method) VALUES (1, 10, 'CARD'); INSERT INTO cash_payment VALUES (currval('payment_payment_id_seq'), 'MAD', 10, 'R-TEST2')",
    "R8 two subtypes": "INSERT INTO payment (res_id, amount_mad, payment_method) VALUES (1, 10, 'CASH'); INSERT INTO cash_payment VALUES (currval('payment_payment_id_seq'), 'MAD', 10, 'R-TEST3'); INSERT INTO card_payment VALUES (currval('payment_payment_id_seq'), 'Visa', '1234', 'ABC123')",
    "R8 dollars in cash": "INSERT INTO payment (res_id, amount_mad, payment_method) VALUES (1, 10, 'CASH'); INSERT INTO cash_payment VALUES (currval('payment_payment_id_seq'), 'USD', 1, 'R-TEST4')",
    "R8 MAD cash amounts differ": "INSERT INTO payment (res_id, amount_mad, payment_method) VALUES (1, 10, 'CASH'); INSERT INTO cash_payment VALUES (currval('payment_payment_id_seq'), 'MAD', 12, 'R-TEST5')",
    "R8 bad method": "INSERT INTO payment (res_id, amount_mad, payment_method) VALUES (1, 10, 'CHEQUE')",
    "R9 three people in a double": """
        INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel) VALUES (1, CURRENT_DATE+40, CURRENT_DATE+41, 'Phone');
        INSERT INTO room_reservation (res_id, room_id, num_guests) VALUES (currval('reservation_res_id_seq'), 3, 3)""",
    "R9 zero guests": """
        INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel) VALUES (1, CURRENT_DATE+40, CURRENT_DATE+41, 'Phone');
        INSERT INTO room_reservation (res_id, room_id, num_guests) VALUES (currval('reservation_res_id_seq'), 3, 0)""",
    "R9 double room for three": "UPDATE room_type SET max_occupancy = 3 WHERE type_name = 'Double Room'",
    "R9 shrink a type below its bookings": "UPDATE room_type SET max_occupancy = 1 WHERE type_name = 'Family Room'",
    "R10 unknown status": "UPDATE reservation SET status = 'no-show' WHERE res_id = 1",
    "R10 confirm without deposit": "UPDATE reservation SET status = 'confirmed' WHERE status = 'pending' AND channel = 'Email'",
    "R10 check in with balance due": "UPDATE reservation SET status = 'checked-in' WHERE res_id = (SELECT min(res_id) FROM reservation WHERE status='confirmed')",
    "R10 skip from pending to checked-in": "UPDATE reservation SET status = 'checked-in' WHERE status = 'pending' AND channel = 'Phone'",
    "R10 reopen a finished stay": "UPDATE reservation SET status = 'confirmed' WHERE res_id = 1",
    "R10 delete a finished stay": "DELETE FROM reservation WHERE res_id = 1",
    "hold longer than 15 minutes": """
        INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel, hold_until) VALUES (1, CURRENT_DATE+40, CURRENT_DATE+41, 'Website', now() + interval '2 hours')""",
    "bad email": "INSERT INTO guest (first_name, last_name, email) VALUES ('A', 'B', 'not-an-email')",
    "bad phone": "INSERT INTO guest (first_name, last_name, phone) VALUES ('A', 'B', '0612345678')",
    "bad channel": """
        INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel) VALUES (1, CURRENT_DATE+40, CURRENT_DATE+41, 'Fax')""",
    "receipt number reused": "INSERT INTO payment (res_id, amount_mad, payment_method) VALUES (1, 10, 'CASH'); INSERT INTO cash_payment VALUES (currval('payment_payment_id_seq'), 'MAD', 10, (SELECT receipt_no FROM cash_payment LIMIT 1))",
    "R7 NaN payment": "INSERT INTO payment (res_id, amount_mad, payment_method) VALUES ((SELECT max(res_id) FROM reservation WHERE status='pending'), 'NaN', 'CASH'); INSERT INTO cash_payment VALUES (currval('payment_payment_id_seq'), 'EUR', 100, 'R-TEST11')",
    "R6 NaN rate": "INSERT INTO room_rate VALUES (1, '2027-01-01', 'NaN')",
    "R9 double room typed in lower case": "INSERT INTO room_type (type_name, bed_config, max_occupancy) VALUES ('double room', 'bunks', 3)",
    "R4 booked after arrival": """
        INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel) VALUES (1, CURRENT_DATE-3, CURRENT_DATE+1, 'Phone')""",
    "R5 history typed in over a finished stay": """
        INSERT INTO reservation (guest_id, booking_date, check_in_date, check_out_date, status, channel)
            SELECT 2, r.booking_date, r.check_in_date, r.check_out_date, 'confirmed', 'Phone' FROM reservation r WHERE r.res_id = 1;
        INSERT INTO room_reservation (res_id, room_id, num_guests, agreed_rate_mad)
            SELECT currval('reservation_res_id_seq'), room_id, 1, agreed_rate_mad FROM room_reservation WHERE res_id = 1 LIMIT 1;
        INSERT INTO payment (res_id, payment_date, amount_mad, payment_method)
            SELECT currval('reservation_res_id_seq'), r.booking_date, 99999, 'CASH' FROM reservation r WHERE r.res_id = 1;
        INSERT INTO cash_payment VALUES (currval('payment_payment_id_seq'), 'MAD', 99999, 'R-TEST20')""",
    "R10 insert a stay as checked-out": """
        INSERT INTO reservation (guest_id, check_in_date, check_out_date, status, channel) VALUES (1, CURRENT_DATE+40, CURRENT_DATE+41, 'checked-out', 'Phone')""",
    "R10 check in before the arrival day": "UPDATE reservation SET status = 'checked-in' WHERE res_id = (SELECT max(res_id) FROM reservation WHERE status = 'confirmed')",
    "R10 confirm a stay whose arrival passed": """
        INSERT INTO reservation (guest_id, booking_date, check_in_date, check_out_date, channel) VALUES (1, CURRENT_DATE-20, CURRENT_DATE-10, CURRENT_DATE-8, 'Phone');
        INSERT INTO room_reservation (res_id, room_id, num_guests, agreed_rate_mad)
            VALUES (currval('reservation_res_id_seq'), 3, 1, rate_for_date(1, CURRENT_DATE-20));
        INSERT INTO payment (res_id, amount_mad, payment_method) VALUES (currval('reservation_res_id_seq'), 5000, 'CASH');
        INSERT INTO cash_payment VALUES (currval('payment_payment_id_seq'), 'MAD', 5000, 'R-TEST21');
        UPDATE reservation SET status = 'confirmed' WHERE res_id = currval('reservation_res_id_seq')""",
    "R2 add a room to a finished stay": """
        INSERT INTO room_reservation (res_id, room_id, num_guests) VALUES (1, (SELECT room_id FROM room WHERE room_id NOT IN (SELECT room_id FROM room_reservation WHERE res_id = 1) LIMIT 1), 1)""",
    "R2 add a room to a stay in house": """
        INSERT INTO room_reservation (res_id, room_id, num_guests) VALUES ((SELECT min(res_id) FROM reservation WHERE status = 'checked-in'), 1, 1)""",
    "R7 delete a payment": "DELETE FROM payment WHERE payment_id = 1",
    "R7 change a payment": "UPDATE payment SET amount_mad = 1 WHERE payment_id = 1",
    "R7 payment dated in the future": """
        INSERT INTO payment (res_id, payment_date, amount_mad, payment_method) VALUES ((SELECT max(res_id) FROM reservation WHERE status='pending'), CURRENT_DATE + 30, 10, 'CASH');
        INSERT INTO cash_payment VALUES (currval('payment_payment_id_seq'), 'MAD', 10, 'R-TEST22')""",
    "R7 payment dated before its booking": """
        INSERT INTO payment (res_id, payment_date, amount_mad, payment_method) VALUES (1, DATE '2020-01-01', 10, 'CASH');
        INSERT INTO cash_payment VALUES (currval('payment_payment_id_seq'), 'MAD', 10, 'R-TEST23')""",
    "R7 negative card payment": """
        INSERT INTO payment (res_id, amount_mad, payment_method) VALUES ((SELECT max(res_id) FROM reservation WHERE status='pending'), -500, 'CARD');
        INSERT INTO card_payment VALUES (currval('payment_payment_id_seq'), 'Visa', '4242', 'ABC123')""",
    "R8 cash with an empty receipt": "INSERT INTO payment (res_id, amount_mad, payment_method) VALUES (1, 10, 'CASH'); INSERT INTO cash_payment VALUES (currval('payment_payment_id_seq'), 'MAD', 10, '  ')",
    "R8 transfer with an empty reference": "INSERT INTO payment (res_id, amount_mad, payment_method) VALUES (1, 10, 'TRANSFER'); INSERT INTO transfer_payment VALUES (currval('payment_payment_id_seq'), 'CIH Bank', '')",
    "R9 double room with a double space": "INSERT INTO room_type (type_name, bed_config, max_occupancy) VALUES ('Double  Room', 'bunks', 3)",
    "R1 same ID number for two people": "INSERT INTO guest (first_name, last_name, id_doc_number) SELECT 'Someone', 'Else', id_doc_number FROM guest WHERE id_doc_number IS NOT NULL LIMIT 1",
    "key changed under its bookings": "UPDATE guest SET guest_id = DEFAULT WHERE guest_id = 1",
}

# the words each refusal must contain. a case refused for some other
# reason fails, so a test can't pass by luck
WHY = {
    "R1 booking without guest": '"guest_id"',
    "R1 guest that does not exist": "reservation_guest_id_fkey",
    "R2 booking with no room": "A booking needs at least one room.",
    "R2 same room twice": "room_reservation_pkey",
    "R2 remove last room of a booking": "A booking needs at least one room.",
    "R3 room without type": '"room_type_id"',
    "R3 delete a type that has rooms": "room_room_type_id_fkey",
    "R3 new type with no room": "needs at least one room.",
    "R4 check-out before check-in": "reservation_stay_dates",
    "R4 zero nights": "reservation_stay_dates",
    "R5 double booking": "is already taken for some of these nights.",
    "R5 confirm into a taken room": "is already taken for some of these nights.",
    "R6 negative rate": "room_rate_nightly_rate_mad_check",
    "R6 wrong agreed price": "MAD a night on the booking date.",
    "R6 change an agreed price": "Only the guest count of a room line can change. Remove the line and add a new one.",
    "R6 change booking date": "The booking date fixes the agreed price, so it cannot change.",
    "R6 delete every rate of a type": "needs at least one rate.",
    "R7 zero payment": "payment_amount_mad_check",
    "R7 payment without booking": '"res_id"',
    "R7 delete a booking that has payments": "payment_res_id_fkey",
    "R8 payment with no subtype": "is CASH, so it needs one cash row and no other kind.",
    "R8 subtype does not match method": "is CARD, so it needs one card row and no other kind.",
    "R8 two subtypes": "is CASH, so it needs one cash row and no other kind.",
    "R8 dollars in cash": "cash_payment_currency_code_check",
    "R8 MAD cash amounts differ": "is MAD cash, so both amounts must be equal.",
    "R8 bad method": "payment_payment_method_check",
    "R9 three people in a double": "sleeps at most 2 guests",
    "R9 zero guests": "room_reservation_num_guests_check",
    "R9 double room for three": "double_room_sleeps_two",
    "R9 shrink a type below its bookings": "would have a booking above its capacity.",
    "R10 unknown status": "Unknown status no-show.",
    "R10 confirm without deposit": "MAD to be confirmed. Paid so far:",
    "R10 check in with balance due": "MAD. Everything is paid by check-in.",
    "R10 skip from pending to checked-in": "A booking cannot go from pending to checked-in.",
    "R10 reopen a finished stay": "A booking cannot go from checked-out to confirmed.",
    "R10 delete a finished stay": "has started, so it stays in the records.",
    "hold longer than 15 minutes": "15 minutes at most",
    "bad email": "guest_email_check",
    "bad phone": "guest_phone_check",
    "bad channel": "reservation_channel_check",
    "receipt number reused": "cash_payment_receipt_no_key",
    "R7 NaN payment": "payment_amount_mad_check",
    "R6 NaN rate": "room_rate_nightly_rate_mad_check",
    "R9 double room typed in lower case": "double_room_sleeps_two",
    "R4 booked after arrival": "booked_before_arrival",
    "R5 history typed in over a finished stay": "is already taken for some of these nights.",
    "R10 insert a stay as checked-out": "A new booking cannot start as checked-out. Confirm it, then check the guest in.",
    "R10 check in before the arrival day": "Check-in opens that day.",
    "R10 confirm a stay whose arrival passed": "which has passed, so it cannot be confirmed.",
    "R2 add a room to a finished stay": "The rooms of a stay cannot change once the guest has checked in.",
    "R2 add a room to a stay in house": "The rooms of a stay cannot change once the guest has checked in.",
    "R7 delete a payment": "is a record of money received, so it cannot be changed or deleted.",
    "R7 change a payment": "is a record of money received, so it cannot be changed or deleted.",
    "R7 payment dated in the future": "which is in the future.",
    "R7 payment dated before its booking": "is dated before its booking was made.",
    "R7 negative card payment": "payment_amount_mad_check",
    "R8 cash with an empty receipt": "cash_payment_receipt_no_check",
    "R8 transfer with an empty reference": "transfer_payment_transfer_ref_check",
    "R9 double room with a double space": "double_room_sleeps_two",
    "R1 same ID number for two people": "guest_id_doc_number_key",
    "key changed under its bookings": "reservation_guest_id_fkey",
    "R3 delete a room that has bookings": "room_reservation_room_id_fkey",
}

GOOD = {
    "same day turnover in room 101": """
        INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel, hold_until) VALUES (2, CURRENT_DATE+2, CURRENT_DATE+3, 'Website', now() + interval '10 minutes');
        INSERT INTO room_reservation (res_id, room_id, num_guests) VALUES (currval('reservation_res_id_seq'), (SELECT room_id FROM room WHERE room_no='101'), 2)""",
    "full booking then confirm": """
        INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel) VALUES (5, CURRENT_DATE+30, CURRENT_DATE+32, 'Phone');
        INSERT INTO room_reservation (res_id, room_id, num_guests) VALUES (currval('reservation_res_id_seq'), (SELECT room_id FROM room WHERE room_no='101'), 2);
        INSERT INTO payment (res_id, amount_mad, payment_method) VALUES (currval('reservation_res_id_seq'), 456, 'TRANSFER');
        INSERT INTO transfer_payment VALUES (currval('payment_payment_id_seq'), 'CIH Bank', 'VIR-TEST-1');
        UPDATE reservation SET status='confirmed' WHERE res_id = currval('reservation_res_id_seq')""",
    "pay balance then check in": """
        INSERT INTO payment (res_id, amount_mad, payment_method)
            SELECT res_id, balance_due_mad, 'CASH' FROM reservation_balance WHERE res_id = (SELECT min(res_id) FROM reservation WHERE status='confirmed');
        INSERT INTO cash_payment SELECT currval('payment_payment_id_seq'), 'MAD', amount_mad, 'R-TEST9' FROM payment WHERE payment_id = currval('payment_payment_id_seq');
        UPDATE reservation SET status='checked-in' WHERE res_id = (SELECT min(res_id) FROM reservation WHERE status='confirmed')""",
    "cancel a pending booking": "UPDATE reservation SET status='cancelled' WHERE status='pending' AND channel='Email'",
    "EUR cash": "INSERT INTO payment (res_id, amount_mad, payment_method) VALUES (1, 1080, 'CASH'); INSERT INTO cash_payment VALUES (currval('payment_payment_id_seq'), 'EUR', 100, 'R-TEST10')",
    "delete a cancelled booking with no payment": "DELETE FROM reservation WHERE status='cancelled' AND res_id = (SELECT max(res_id) FROM reservation WHERE status='cancelled')",
}


@pytest.fixture(scope="module")
def conn(fresh_db):
    with psycopg.connect(fresh_db, autocommit=True) as c:
        yield c


def test_every_bad_case_says_why():
    assert set(WHY) == set(BAD)


@pytest.mark.parametrize("name", BAD.keys())
def test_bad_case_is_refused(conn, name):
    with pytest.raises(psycopg.Error) as refused:
        with conn.transaction():
            conn.execute(BAD[name])
    assert WHY[name] in refused.value.diag.message_primary


class Rollback(Exception):
    pass


@pytest.mark.parametrize("sql", GOOD.values(), ids=GOOD.keys())
def test_good_case_goes_through(conn, sql):
    # roll back so the next case sees the same data
    with pytest.raises(Rollback):
        with conn.transaction():
            conn.execute(sql)
            conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
            raise Rollback


def race_once(dsn, repeatable_read=False):
    barrier, outcome = threading.Barrier(2), []

    def desk():
        with psycopg.connect(dsn) as c:
            try:
                if repeatable_read:
                    c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
                    c.execute('SELECT count(*) FROM room')  # establish both snapshots
                barrier.wait(timeout=10)
                res_id = c.execute("""INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel, hold_until)
                                      VALUES (5, CURRENT_DATE + 60, CURRENT_DATE + 63, 'Website', now() + interval '10 minutes')
                                      RETURNING res_id""").fetchone()[0]
                c.execute("INSERT INTO room_reservation (res_id, room_id, num_guests) VALUES (%s, 14, 1)", (res_id,))
                c.commit()
                outcome.append("won")
            except psycopg.Error:
                outcome.append("refused")

    desks = [threading.Thread(target=desk) for _ in range(2)]
    for t in desks:
        t.start()
    for t in desks:
        t.join()
    with psycopg.connect(dsn, autocommit=True) as c:
        c.execute("DELETE FROM reservation WHERE guest_id = 5 AND check_in_date = CURRENT_DATE + 60")
    return sorted(outcome)


@pytest.mark.parametrize("round_no", range(5))
def test_two_desks_same_room_only_one_wins(fresh_db, round_no):
    # R5 under load where both commit at once and the advisory lock lets one through
    assert race_once(fresh_db) == ["refused", "won"]


def test_repeatable_read_cannot_double_book(fresh_db):
    assert race_once(fresh_db, repeatable_read=True) == ["refused", "won"]
