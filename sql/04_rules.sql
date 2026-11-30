-- MyRiad business rule helpers
-- Run after 01 02 and 03.
-- The app calls these so deposit overlap and occupancy stay in PostgreSQL.

BEGIN;
SET LOCAL search_path TO myriad, pg_catalog;

-- Rule 9: guest count cannot exceed the room type max.
CREATE OR REPLACE FUNCTION assert_occupancy(p_room_id integer, p_num_guests integer)
RETURNS void
LANGUAGE plpgsql
STABLE
SET search_path TO myriad, pg_catalog
AS $$
DECLARE
  v_max smallint;
  v_no  varchar;
BEGIN
  SELECT rt.max_occupancy, rm.room_no
    INTO v_max, v_no
  FROM room rm
  JOIN room_type rt ON rt.room_type_id = rm.room_type_id
  WHERE rm.room_id = p_room_id;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'Room % does not exist.', p_room_id USING ERRCODE = '23503';
  END IF;

  IF p_num_guests < 1 OR p_num_guests > v_max THEN
    RAISE EXCEPTION 'Room % allows 1 to % guests.', v_no, v_max USING ERRCODE = '23514';
  END IF;
END;
$$;

-- Rule 5: no overlapping confirmed or checked in stay on the same room.
CREATE OR REPLACE FUNCTION assert_no_overlap(p_res_id integer)
RETURNS void
LANGUAGE plpgsql
STABLE
SET search_path TO myriad, pg_catalog
AS $$
DECLARE
  v_room varchar;
BEGIN
  SELECT physical.room_no INTO v_room
  FROM room_reservation chosen
  JOIN reservation stay ON stay.res_id = chosen.res_id
  JOIN room physical ON physical.room_id = chosen.room_id
  JOIN room_reservation other
    ON other.room_id = chosen.room_id
   AND other.res_id <> chosen.res_id
  JOIN reservation occupied ON occupied.res_id = other.res_id
  WHERE chosen.res_id = p_res_id
    AND occupied.status IN ('confirmed', 'checked-in')
    AND occupied.check_in_date  < stay.check_out_date
    AND occupied.check_out_date > stay.check_in_date
  ORDER BY physical.room_no
  LIMIT 1;

  IF FOUND THEN
    RAISE EXCEPTION 'Room % is held by an overlapping reservation.', v_room
      USING ERRCODE = '23P01';
  END IF;
END;
$$;

-- Allowed status moves plus Rules 5 and 10.
CREATE OR REPLACE FUNCTION set_reservation_status(p_res_id integer, p_new_status varchar)
RETURNS reservation
LANGUAGE plpgsql
SET search_path TO myriad, pg_catalog
AS $$
DECLARE
  v_old reservation%ROWTYPE;
  v_fin reservation_financials%ROWTYPE;
BEGIN
  SELECT * INTO v_old FROM reservation WHERE res_id = p_res_id FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Reservation % not found.', p_res_id USING ERRCODE = 'P0002';
  END IF;

  IF v_old.status = p_new_status THEN
    RETURN v_old;
  END IF;

  IF NOT (
       (v_old.status = 'pending'    AND p_new_status IN ('confirmed', 'cancelled'))
    OR (v_old.status = 'confirmed'  AND p_new_status IN ('checked-in', 'cancelled'))
    OR (v_old.status = 'checked-in' AND p_new_status = 'checked-out')
  ) THEN
    RAISE EXCEPTION 'Cannot move from % to %.', v_old.status, p_new_status
      USING ERRCODE = '23514';
  END IF;

  SELECT * INTO v_fin FROM reservation_financials WHERE res_id = p_res_id;

  IF v_fin.room_count < 1 THEN
    RAISE EXCEPTION 'Reservation % needs at least one room.', p_res_id
      USING ERRCODE = '23514';
  END IF;

  IF p_new_status IN ('confirmed', 'checked-in') THEN
    PERFORM assert_no_overlap(p_res_id);
    IF v_fin.paid_mad < v_fin.deposit_required_mad THEN
      RAISE EXCEPTION 'Need at least % MAD paid. Received % MAD.',
        round(v_fin.deposit_required_mad, 2), round(v_fin.paid_mad, 2)
        USING ERRCODE = '23514';
    END IF;
  END IF;

  IF p_new_status IN ('checked-in', 'checked-out') AND v_fin.balance_due_mad > 0 THEN
    RAISE EXCEPTION 'Collect the remaining % MAD before check in.',
      round(v_fin.balance_due_mad, 2)
      USING ERRCODE = '23514';
  END IF;

  UPDATE reservation
     SET status = p_new_status
   WHERE res_id = p_res_id
   RETURNING * INTO v_old;

  RETURN v_old;
END;
$$;

COMMIT;
