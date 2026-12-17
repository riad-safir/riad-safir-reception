BEGIN;
SET LOCAL search_path TO myriad, pg_catalog;

CREATE FUNCTION pg_temp.expect_error(statement text, expected_message text, expected_state text DEFAULT '23514')
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  BEGIN
    EXECUTE statement;
    SET CONSTRAINTS ALL IMMEDIATE;
  EXCEPTION WHEN OTHERS THEN
    IF SQLSTATE <> expected_state OR position(expected_message IN SQLERRM) = 0 THEN
      RAISE;
    END IF;
    RETURN;
  END;
  RAISE EXCEPTION 'Expected % from %', expected_message, statement;
END;
$$;

DO $$
DECLARE
  v_type integer;
  v_room integer;
  v_booking integer;
  v_guest integer;
  v_held integer;
BEGIN
  IF NOT EXISTS (SELECT FROM expected_arrivals() WHERE res_id = 1 AND room_nos = '101, 102' AND balance_due_mad = 1980)
     OR EXISTS (SELECT FROM rooms_available(business_today(), business_today() + 2) WHERE room_no = '101')
     OR NOT EXISTS (SELECT FROM rooms_available(business_today() + 2, business_today() + 3) WHERE room_no = '101') THEN
    RAISE EXCEPTION 'Availability, same-day turnover or arrivals differs from the sample';
  END IF;
  IF NOT EXISTS (
    SELECT FROM reservation_financials f JOIN payment p USING (res_id) JOIN cash_payment c USING (payment_id)
    WHERE f.res_id = 3 AND f.balance_due_mad = 0 AND p.amount_mad = 500
      AND c.currency_code = 'EUR' AND c.amount_in_currency = 47
  ) THEN
    RAISE EXCEPTION 'Sample EUR cash receipt or balance is missing';
  END IF;

  PERFORM pg_temp.expect_error(
    $sql$UPDATE guest SET email = 'invalid' WHERE guest_id = 1$sql$, 'guest_email_format');
  PERFORM pg_temp.expect_error(
    $sql$UPDATE guest SET phone = '0601234567' WHERE guest_id = 1$sql$, 'guest_phone_format');
  PERFORM pg_temp.expect_error(
    $sql$UPDATE room_reservation SET num_guests = 3 WHERE res_id = 1 AND room_id = 1$sql$, 'allows 1 to 2');
  PERFORM pg_temp.expect_error(
    $sql$INSERT INTO payment (res_id, amount_mad, payment_method) VALUES (2, 10, 'CASH')$sql$,
    'needs exactly one');
  PERFORM pg_temp.expect_error(
    $sql$INSERT INTO payment (res_id, amount_mad, payment_method, payment_date)
         VALUES (2, 1125, 'CASH', business_today() + 1)$sql$, 'dated in the future');
  PERFORM pg_temp.expect_error(
    $sql$UPDATE payment SET payment_date = business_today() + 1 WHERE payment_id = 1$sql$, 'dated in the future');
  PERFORM pg_temp.expect_error(
    $sql$UPDATE reservation SET status = 'confirmed' WHERE res_id = 2$sql$, 'Need at least');
  PERFORM pg_temp.expect_error(
    $sql$UPDATE reservation SET status = 'checked-in' WHERE res_id = 1$sql$, 'Collect the remaining');

  v_guest := add_guest('Demo', 'Guest', 'demo.guest@example.test', '+212600000007');
  v_held := create_reservation(v_guest, business_today() + 12, business_today() + 14, 'Demo', ARRAY[4], ARRAY[2]);
  SET CONSTRAINTS ALL IMMEDIATE;
  SET CONSTRAINTS ALL DEFERRED;
  PERFORM pg_temp.expect_error(
    format('UPDATE reservation SET hold_until = clock_timestamp() + interval ''1 day'' WHERE res_id = %s', v_held),
    'at most 15 minutes');
  PERFORM pg_temp.expect_error(
    format('SELECT create_reservation(%s, business_today() + 13, business_today() + 15, ''Demo'', ARRAY[4], ARRAY[1])', v_guest),
    'overlapping reservation', '23P01');
  UPDATE reservation SET hold_until = NULL WHERE res_id = v_held;
  PERFORM pg_temp.expect_error(
    format('UPDATE reservation SET hold_until = clock_timestamp() + interval ''1 minute'' WHERE res_id = %s', v_held),
    'cannot be extended or restarted');

  INSERT INTO room_type (type_name, bed_config, max_occupancy) VALUES ('Demo category', 'King', 2)
  RETURNING room_type_id INTO v_type;
  INSERT INTO room (room_type_id, room_no) VALUES (v_type, 'DEMO') RETURNING room_id INTO v_room;
  INSERT INTO room_rate (room_type_id, rate_start_date, nightly_rate_mad)
  VALUES (v_type, business_today() - 90, 700), (v_type, business_today() - 30, 800);
  INSERT INTO reservation (guest_id, booking_date, check_in_date, check_out_date, channel)
  VALUES (v_guest, business_today() - 60, business_today() + 20, business_today() + 21, 'Demo')
  RETURNING res_id INTO v_booking;
  INSERT INTO room_reservation (res_id, room_id, num_guests, agreed_rate_mad)
  VALUES (v_booking, v_room, 1, 700), (v_booking, 4, 1, rate_for_date(1, business_today() - 60));
  SET CONSTRAINTS ALL IMMEDIATE;
  SET CONSTRAINTS ALL DEFERRED;

  DELETE FROM room_reservation WHERE res_id = v_booking AND room_id = v_room;
  DELETE FROM room_rate WHERE room_type_id = v_type AND rate_start_date = business_today() - 90;
  SET CONSTRAINTS ALL IMMEDIATE;
  PERFORM pg_temp.expect_error(
    format('INSERT INTO room_reservation VALUES (%s, %s, 1, 700)', v_booking, v_room), 'rate covering the booking date');
  INSERT INTO room_rate (room_type_id, rate_start_date, nightly_rate_mad)
  VALUES (v_type, business_today() - 90, 725);
  PERFORM pg_temp.expect_error(
    format('INSERT INTO room_reservation VALUES (%s, %s, 1, 725)', v_booking, v_room), 'agreed nightly rate cannot be changed');
  INSERT INTO room_reservation VALUES (v_booking, v_room, 1, 700);

  SET CONSTRAINTS ALL DEFERRED;
  PERFORM add_payment(1, 1980, 'CASH', p_receipt_no => 'DEMO-FINAL');
  PERFORM set_reservation_status(1, 'checked-in');
  PERFORM set_reservation_status(1, 'checked-out');
  PERFORM pg_temp.expect_error(
    $sql$DELETE FROM room_reservation WHERE res_id = 1 AND room_id = 1$sql$, 'cannot change after check-out');
  PERFORM pg_temp.expect_error(
    $sql$INSERT INTO room_reservation VALUES (1, 4, 1, 720)$sql$, 'cannot change after check-out');
  PERFORM pg_temp.expect_error(
    $sql$UPDATE reservation SET check_out_date = check_out_date - 1 WHERE res_id = 1$sql$, 'dates cannot change after check-out');
  PERFORM pg_temp.expect_error(
    $sql$DELETE FROM reservation WHERE res_id = 1$sql$, 'completed reservation must be retained');
  IF NOT EXISTS (SELECT FROM reservation_financials WHERE res_id = 1 AND room_count = 2 AND charge_mad = 2880 AND balance_due_mad = 0) THEN
    RAISE EXCEPTION 'The completed stay did not retain its original charges';
  END IF;
END;
$$;

SELECT 'All database requirement checks passed' AS result;
ROLLBACK;
