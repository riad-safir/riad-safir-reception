BEGIN;
SET LOCAL search_path TO myriad, pg_catalog;

ALTER TABLE reservation
  ADD COLUMN IF NOT EXISTS hold_until timestamptz;

ALTER TABLE guest
  DROP CONSTRAINT IF EXISTS guest_email_format,
  DROP CONSTRAINT IF EXISTS guest_phone_format;
ALTER TABLE guest
  ADD CONSTRAINT guest_email_format CHECK (
    email COLLATE "C" ~ '^[A-Za-z0-9_%+-]+([.][A-Za-z0-9_%+-]+)*@([A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?[.])+[A-Za-z]{2,}$'
  ),
  ADD CONSTRAINT guest_phone_format CHECK (phone COLLATE "C" ~ '^[+][1-9][0-9]{6,14}$');

ALTER TABLE cash_payment DROP CONSTRAINT IF EXISTS cash_payment_currency_code_check;
ALTER TABLE cash_payment DROP CONSTRAINT IF EXISTS cash_payment_currency_mad;
ALTER TABLE cash_payment DROP CONSTRAINT IF EXISTS cash_payment_currency_mad_or_eur;
ALTER TABLE cash_payment
  ADD CONSTRAINT cash_payment_currency_mad_or_eur
  CHECK (currency_code IN ('MAD', 'EUR'));

ALTER TABLE room_rate DROP CONSTRAINT IF EXISTS room_rate_finite_price;
ALTER TABLE room_rate ADD CONSTRAINT room_rate_finite_price
  CHECK (nightly_rate_mad <> 'NaN'::numeric);
ALTER TABLE room_reservation DROP CONSTRAINT IF EXISTS allocation_finite_price;
ALTER TABLE room_reservation ADD CONSTRAINT allocation_finite_price
  CHECK (agreed_rate_mad <> 'NaN'::numeric);

-- Serialize writes that affect the same cross-table rules in this single riad.
-- Updating the lock row also makes stale REPEATABLE READ writers retry.
CREATE SCHEMA IF NOT EXISTS myriad_internal;
CREATE TABLE IF NOT EXISTS myriad_internal.write_gate (
  singleton boolean PRIMARY KEY CHECK (singleton)
);
INSERT INTO myriad_internal.write_gate VALUES (true) ON CONFLICT DO NOTHING;

CREATE OR REPLACE FUNCTION lock_booking_writes()
RETURNS void
LANGUAGE sql
SECURITY DEFINER
SET search_path TO pg_catalog
AS $$
  UPDATE myriad_internal.write_gate SET singleton = true WHERE singleton;
$$;

CREATE OR REPLACE FUNCTION trg_lock_booking_writes()
RETURNS trigger LANGUAGE plpgsql SET search_path TO myriad, pg_catalog AS $$
BEGIN
  IF TG_OP = 'TRUNCATE' THEN
    RAISE EXCEPTION 'Use DELETE so PostgreSQL can check related records.'
      USING ERRCODE = '23514';
  END IF;
  PERFORM lock_booking_writes();
  RETURN NULL;
END;
$$;

DO $$
DECLARE
  v_table text;
BEGIN
  FOREACH v_table IN ARRAY ARRAY[
    'reservation', 'room_reservation', 'payment', 'card_payment', 'cash_payment',
    'transfer_payment', 'room_type', 'room', 'room_rate'
  ] LOOP
    EXECUTE format('DROP TRIGGER IF EXISTS lock_writes ON myriad.%I', v_table);
    EXECUTE format('DROP TRIGGER IF EXISTS protect_checked_tables ON myriad.%I', v_table);
    EXECUTE format(
      'CREATE TRIGGER lock_writes BEFORE INSERT OR UPDATE OR DELETE OR TRUNCATE ON myriad.%I
       FOR EACH STATEMENT EXECUTE FUNCTION myriad.trg_lock_booking_writes()', v_table
    );
  END LOOP;
END;
$$;

-- Retain the agreed price if a room is removed and later restored to the same booking.
CREATE TABLE IF NOT EXISTS myriad_internal.agreed_room_rate (
  res_id integer,
  room_id integer,
  agreed_rate_mad numeric(10, 2) NOT NULL,
  PRIMARY KEY (res_id, room_id)
);
ALTER TABLE myriad_internal.agreed_room_rate
  DROP CONSTRAINT IF EXISTS agreed_room_rate_res_id_fkey,
  DROP CONSTRAINT IF EXISTS agreed_room_rate_room_id_fkey,
  ADD CONSTRAINT agreed_room_rate_res_id_fkey FOREIGN KEY (res_id)
    REFERENCES reservation (res_id) ON UPDATE RESTRICT ON DELETE CASCADE,
  ADD CONSTRAINT agreed_room_rate_room_id_fkey FOREIGN KEY (room_id)
    REFERENCES room (room_id) ON UPDATE RESTRICT ON DELETE CASCADE;
INSERT INTO myriad_internal.agreed_room_rate (res_id, room_id, agreed_rate_mad)
SELECT res_id, room_id, agreed_rate_mad FROM room_reservation
ON CONFLICT (res_id, room_id) DO NOTHING;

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
  FROM myriad.room rm
  JOIN myriad.room_type rt ON rt.room_type_id = rm.room_type_id
  WHERE rm.room_id = p_room_id;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'Room % does not exist.', p_room_id USING ERRCODE = '23503';
  END IF;

  IF p_num_guests < 1 OR p_num_guests > v_max THEN
    RAISE EXCEPTION 'Room % allows 1 to % guests.', v_no, v_max USING ERRCODE = '23514';
  END IF;
END;
$$;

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
    AND reservation_holds_room(occupied.status, occupied.hold_until)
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

CREATE OR REPLACE FUNCTION assert_reservation_has_room(p_res_id integer)
RETURNS void
LANGUAGE plpgsql
STABLE
SET search_path TO myriad, pg_catalog
AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM reservation WHERE res_id = p_res_id) THEN
    RETURN;
  END IF;

  IF NOT EXISTS (SELECT 1 FROM room_reservation WHERE res_id = p_res_id) THEN
    RAISE EXCEPTION 'Reservation % needs at least one room.', p_res_id
      USING ERRCODE = '23514';
  END IF;
END;
$$;

CREATE OR REPLACE FUNCTION assert_payment_hierarchy(p_payment_id integer)
RETURNS void
LANGUAGE plpgsql
STABLE
SET search_path TO myriad, pg_catalog
AS $$
DECLARE
  v_method varchar;
  v_amount_mad numeric;
  v_card boolean;
  v_cash boolean;
  v_xfer boolean;
  v_n integer;
BEGIN
  SELECT payment_method, amount_mad INTO v_method, v_amount_mad
  FROM payment
  WHERE payment_id = p_payment_id;

  IF NOT FOUND THEN
    RETURN;
  END IF;

  v_card := EXISTS (SELECT 1 FROM card_payment WHERE payment_id = p_payment_id);
  v_cash := EXISTS (SELECT 1 FROM cash_payment WHERE payment_id = p_payment_id);
  v_xfer := EXISTS (SELECT 1 FROM transfer_payment WHERE payment_id = p_payment_id);
  v_n := v_card::integer + v_cash::integer + v_xfer::integer;

  IF v_n <> 1 THEN
    RAISE EXCEPTION 'Payment % needs exactly one of card cash or transfer.', p_payment_id
      USING ERRCODE = '23514';
  END IF;

  IF v_method = 'CARD' AND NOT v_card THEN
    RAISE EXCEPTION 'Payment % is CARD but has no card_payment row.', p_payment_id
      USING ERRCODE = '23514';
  ELSIF v_method = 'CASH' AND NOT v_cash THEN
    RAISE EXCEPTION 'Payment % is CASH but has no cash_payment row.', p_payment_id
      USING ERRCODE = '23514';
  ELSIF v_method = 'TRANSFER' AND NOT v_xfer THEN
    RAISE EXCEPTION 'Payment % is TRANSFER but has no transfer_payment row.', p_payment_id
      USING ERRCODE = '23514';
  END IF;
  IF EXISTS (
    SELECT 1 FROM cash_payment
    WHERE payment_id = p_payment_id AND currency_code = 'MAD'
      AND amount_in_currency <> v_amount_mad
  ) THEN
    RAISE EXCEPTION 'For MAD cash, the original amount must match the amount in MAD.'
      USING ERRCODE = '23514';
  END IF;
END;
$$;

CREATE OR REPLACE FUNCTION assert_reservation_ready(p_res_id integer)
RETURNS void
LANGUAGE plpgsql
SET search_path TO myriad, pg_catalog
AS $$
DECLARE
  v_booking reservation%ROWTYPE;
  v_fin reservation_financials%ROWTYPE;
BEGIN
  SELECT * INTO v_booking FROM reservation WHERE res_id = p_res_id;
  IF NOT FOUND THEN
    RETURN;
  END IF;

  PERFORM assert_reservation_has_room(p_res_id);
  IF reservation_holds_room(v_booking.status, v_booking.hold_until) THEN
    PERFORM assert_no_overlap(p_res_id);
  END IF;

  IF v_booking.status IN ('pending', 'cancelled') THEN
    RETURN;
  END IF;
  SELECT * INTO v_fin FROM reservation_financials WHERE res_id = p_res_id;

  IF v_booking.status IN ('confirmed', 'checked-in')
     AND v_fin.paid_mad < v_fin.deposit_required_mad THEN
    RAISE EXCEPTION 'Need at least % MAD paid. Received % MAD.',
      round(v_fin.deposit_required_mad, 2), round(v_fin.paid_mad, 2)
      USING ERRCODE = '23514';
  END IF;

  IF v_booking.status IN ('checked-in', 'checked-out') AND v_fin.balance_due_mad > 0 THEN
    RAISE EXCEPTION 'Collect the remaining % MAD first.',
      round(v_fin.balance_due_mad, 2)
      USING ERRCODE = '23514';
  END IF;
END;
$$;

CREATE OR REPLACE FUNCTION trg_reservation_status()
RETURNS trigger LANGUAGE plpgsql SET search_path TO myriad, pg_catalog AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF OLD.status = 'checked-out' THEN
      RAISE EXCEPTION 'A completed reservation must be retained.' USING ERRCODE = '23514';
    END IF;
    RETURN OLD;
  END IF;
  IF TG_OP = 'INSERT' THEN
    IF NEW.status <> 'pending' THEN
      RAISE EXCEPTION 'A reservation starts as pending.' USING ERRCODE = '23514';
    END IF;
  ELSE
    IF OLD.booking_date IS DISTINCT FROM NEW.booking_date THEN
      RAISE EXCEPTION 'The booking date sets the agreed price and cannot be changed.'
        USING ERRCODE = '23514';
    END IF;
    IF OLD.status = 'checked-out' AND (OLD.check_in_date, OLD.check_out_date)
       IS DISTINCT FROM (NEW.check_in_date, NEW.check_out_date) THEN
      RAISE EXCEPTION 'Stay dates cannot change after check-out.' USING ERRCODE = '23514';
    END IF;
    IF OLD.status IS DISTINCT FROM NEW.status AND NOT (
         (OLD.status = 'pending'    AND NEW.status IN ('confirmed', 'cancelled'))
      OR (OLD.status = 'confirmed'  AND NEW.status IN ('checked-in', 'cancelled'))
      OR (OLD.status = 'checked-in' AND NEW.status = 'checked-out')
    ) THEN
      RAISE EXCEPTION 'Cannot move from % to %.', OLD.status, NEW.status
        USING ERRCODE = '23514';
    END IF;
  END IF;
  IF NEW.status <> 'pending' THEN
    NEW.hold_until := NULL;
  ELSIF NEW.hold_until IS NOT NULL THEN
    IF NOT isfinite(NEW.hold_until)
       OR NEW.hold_until > clock_timestamp() + make_interval(mins => pending_hold_minutes()) THEN
      RAISE EXCEPTION 'A pending hold can last at most % minutes.', pending_hold_minutes()
        USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'UPDATE' AND (OLD.hold_until IS NULL OR NEW.hold_until > OLD.hold_until) THEN
      RAISE EXCEPTION 'A pending hold cannot be extended or restarted.' USING ERRCODE = '23514';
    END IF;
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS reservation_status_checks ON reservation;
CREATE TRIGGER reservation_status_checks
  BEFORE INSERT OR UPDATE OR DELETE ON reservation
  FOR EACH ROW EXECUTE FUNCTION trg_reservation_status();

CREATE OR REPLACE FUNCTION set_reservation_status(p_res_id integer, p_new_status varchar)
RETURNS reservation
LANGUAGE plpgsql
SET search_path TO myriad, pg_catalog
AS $$
DECLARE
  v_booking reservation%ROWTYPE;
BEGIN
  UPDATE reservation SET status = p_new_status WHERE res_id = p_res_id
  RETURNING * INTO v_booking;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Reservation % not found.', p_res_id USING ERRCODE = 'P0002';
  END IF;
  PERFORM assert_reservation_ready(p_res_id);
  RETURN v_booking;
END;
$$;

CREATE OR REPLACE FUNCTION trg_room_occupancy()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO pg_catalog, pg_temp
AS $$
DECLARE
  v_status varchar;
  v_catalogue_rate numeric;
  v_agreed_rate numeric;
BEGIN
  IF TG_OP <> 'INSERT' AND EXISTS (
    SELECT 1 FROM myriad.reservation WHERE res_id = OLD.res_id AND status = 'checked-out'
  ) THEN
    RAISE EXCEPTION 'Room allocations cannot change after check-out.' USING ERRCODE = '23514';
  END IF;
  IF TG_OP = 'DELETE' THEN
    RETURN OLD;
  END IF;

  PERFORM myriad.assert_occupancy(NEW.room_id, NEW.num_guests);
  SELECT b.status, myriad.rate_for_date(r.room_type_id, b.booking_date)
  INTO v_status, v_catalogue_rate
  FROM myriad.reservation b CROSS JOIN myriad.room r
  WHERE b.res_id = NEW.res_id AND r.room_id = NEW.room_id;
  IF NOT FOUND THEN
    RETURN NEW; -- The allocation foreign keys report missing rows.
  END IF;
  IF v_status = 'checked-out' THEN
    RAISE EXCEPTION 'Room allocations cannot change after check-out.' USING ERRCODE = '23514';
  END IF;
  IF v_catalogue_rate IS NULL THEN
    RAISE EXCEPTION 'An allocation needs a catalogue rate covering the booking date.'
      USING ERRCODE = '23514';
  END IF;

  SELECT agreed_rate_mad INTO v_agreed_rate
  FROM myriad_internal.agreed_room_rate
  WHERE res_id = NEW.res_id AND room_id = NEW.room_id;

  IF FOUND THEN
    IF NEW.agreed_rate_mad IS DISTINCT FROM v_agreed_rate THEN
      RAISE EXCEPTION 'An agreed nightly rate cannot be changed.' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
  END IF;

  IF NEW.agreed_rate_mad IS DISTINCT FROM v_catalogue_rate THEN
    RAISE EXCEPTION 'An allocation must use the room rate in force on the booking date.'
      USING ERRCODE = '23514';
  END IF;

  INSERT INTO myriad_internal.agreed_room_rate (res_id, room_id, agreed_rate_mad)
  VALUES (NEW.res_id, NEW.room_id, NEW.agreed_rate_mad);
  RETURN NEW;
END;
$$;
REVOKE EXECUTE ON FUNCTION trg_room_occupancy() FROM PUBLIC;

CREATE OR REPLACE FUNCTION trg_payment_date()
RETURNS trigger LANGUAGE plpgsql SET search_path TO myriad, pg_catalog AS $$
BEGIN
  IF NEW.payment_date > business_today() THEN
    RAISE EXCEPTION 'A received payment cannot be dated in the future.' USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS payment_received_date ON payment;
CREATE TRIGGER payment_received_date
  BEFORE INSERT OR UPDATE OF payment_date ON payment
  FOR EACH ROW EXECUTE FUNCTION trg_payment_date();

CREATE OR REPLACE FUNCTION trg_reservation_integrity()
RETURNS trigger
LANGUAGE plpgsql
SET search_path TO myriad, pg_catalog
AS $$
BEGIN
  IF TG_TABLE_NAME = 'reservation' THEN
    IF TG_OP = 'DELETE' THEN
      RETURN OLD;
    END IF;
    PERFORM assert_reservation_ready(NEW.res_id);
    RETURN NEW;
  END IF;

  IF TG_OP = 'DELETE' THEN
    PERFORM assert_reservation_ready(OLD.res_id);
    RETURN OLD;
  END IF;

  PERFORM assert_reservation_ready(NEW.res_id);
  IF TG_OP = 'UPDATE' AND OLD.res_id <> NEW.res_id THEN
    PERFORM assert_reservation_ready(OLD.res_id);
  END IF;
  RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION trg_payment_hierarchy()
RETURNS trigger
LANGUAGE plpgsql
SET search_path TO myriad, pg_catalog
AS $$
BEGIN
  IF TG_TABLE_NAME = 'payment' THEN
    IF TG_OP <> 'DELETE' THEN
      PERFORM assert_payment_hierarchy(NEW.payment_id);
      PERFORM assert_reservation_ready(NEW.res_id);
    END IF;
    IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE' AND OLD.res_id <> NEW.res_id) THEN
      PERFORM assert_reservation_ready(OLD.res_id);
    END IF;
    RETURN NULL;
  END IF;

  IF TG_OP = 'DELETE' THEN
    PERFORM assert_payment_hierarchy(OLD.payment_id);
    RETURN OLD;
  END IF;

  PERFORM assert_payment_hierarchy(NEW.payment_id);
  IF TG_OP = 'UPDATE' AND OLD.payment_id <> NEW.payment_id THEN
    PERFORM assert_payment_hierarchy(OLD.payment_id);
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS room_occupancy ON room_reservation;
CREATE TRIGGER room_occupancy
  BEFORE INSERT OR UPDATE OR DELETE ON room_reservation
  FOR EACH ROW EXECUTE FUNCTION trg_room_occupancy();

DROP TRIGGER IF EXISTS reservation_needs_room ON reservation;
CREATE CONSTRAINT TRIGGER reservation_needs_room
  AFTER INSERT OR UPDATE ON reservation
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION trg_reservation_integrity();

DROP TRIGGER IF EXISTS allocation_keeps_room ON room_reservation;
CREATE CONSTRAINT TRIGGER allocation_keeps_room
  AFTER INSERT OR UPDATE OR DELETE ON room_reservation
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION trg_reservation_integrity();

DROP FUNCTION IF EXISTS trg_reservation_has_room();

DROP TRIGGER IF EXISTS payment_needs_subtype ON payment;
CREATE CONSTRAINT TRIGGER payment_needs_subtype
  AFTER INSERT OR UPDATE OR DELETE ON payment
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION trg_payment_hierarchy();

DROP TRIGGER IF EXISTS card_keeps_payment ON card_payment;
CREATE CONSTRAINT TRIGGER card_keeps_payment
  AFTER INSERT OR UPDATE OR DELETE ON card_payment
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION trg_payment_hierarchy();

DROP TRIGGER IF EXISTS cash_keeps_payment ON cash_payment;
CREATE CONSTRAINT TRIGGER cash_keeps_payment
  AFTER INSERT OR UPDATE OR DELETE ON cash_payment
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION trg_payment_hierarchy();

DROP TRIGGER IF EXISTS transfer_keeps_payment ON transfer_payment;
CREATE CONSTRAINT TRIGGER transfer_keeps_payment
  AFTER INSERT OR UPDATE OR DELETE ON transfer_payment
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION trg_payment_hierarchy();

DROP FUNCTION IF EXISTS record_payment(integer, numeric, varchar, varchar, varchar, varchar, varchar, varchar, varchar);
DROP FUNCTION IF EXISTS create_booking(integer, date, date, varchar, integer, integer);
DROP FUNCTION IF EXISTS register_guest(varchar, varchar, varchar, varchar);

DROP FUNCTION IF EXISTS add_payment(
  integer, numeric, varchar, varchar, varchar, varchar, varchar, varchar, varchar
);
DROP FUNCTION IF EXISTS add_payment(
  integer, numeric, varchar, varchar, varchar, varchar, varchar, varchar, varchar, varchar, numeric
);

CREATE OR REPLACE FUNCTION add_payment(
    p_res_id integer,
    p_amount_mad numeric,
    p_method varchar,
    p_card_brand varchar DEFAULT NULL,
    p_card_last4 varchar DEFAULT NULL,
    p_auth_code varchar DEFAULT NULL,
    p_receipt_no varchar DEFAULT NULL,
    p_bank_name varchar DEFAULT NULL,
    p_transfer_ref varchar DEFAULT NULL,
    p_currency_code varchar DEFAULT 'MAD',
    p_amount_in_currency numeric DEFAULT NULL
)
RETURNS integer
LANGUAGE plpgsql
SET search_path TO myriad, pg_catalog
AS $$
DECLARE
  v_payment_id integer;
  v_currency varchar;
  v_cash_amount numeric;
BEGIN
  IF p_amount_mad IS NULL OR p_amount_mad <= 0 OR p_amount_mad > 1000000 THEN
    RAISE EXCEPTION 'Booked amount must be between 0.01 and 1000000 MAD'
      USING ERRCODE = '23514';
  END IF;

  IF p_method = 'CARD' THEN
    IF p_card_brand IS NULL OR NOT EXISTS (
      SELECT 1 FROM card_brand WHERE brand_name = p_card_brand
    ) THEN
      RAISE EXCEPTION 'Pick a card brand from the list'
        USING ERRCODE = '23514';
    END IF;
    IF p_card_last4 IS NULL OR p_card_last4 !~ '^[0-9]{4}$' THEN
      RAISE EXCEPTION 'CARD last4 must be exactly 4 digits'
        USING ERRCODE = '23514';
    END IF;
    IF p_auth_code IS NULL OR p_auth_code !~ '^[A-Za-z0-9-]{4,40}$' THEN
      RAISE EXCEPTION 'Enter a valid card auth code'
        USING ERRCODE = '23514';
    END IF;
  ELSIF p_method = 'CASH' THEN
    IF p_receipt_no IS NULL OR p_receipt_no !~ '^[A-Za-z0-9-]{3,40}$' THEN
      RAISE EXCEPTION 'Cash needs a receipt number'
        USING ERRCODE = '23514';
    END IF;
    v_currency := COALESCE(NULLIF(trim(p_currency_code), ''), 'MAD');
    IF v_currency NOT IN ('MAD', 'EUR') THEN
      RAISE EXCEPTION 'Cash currency must be MAD or EUR'
        USING ERRCODE = '23514';
    END IF;
    IF v_currency = 'EUR' AND p_amount_in_currency IS NULL THEN
      RAISE EXCEPTION 'For EUR cash, enter the euros received.'
        USING ERRCODE = '23514';
    END IF;
    v_cash_amount := COALESCE(p_amount_in_currency, p_amount_mad);
    IF v_cash_amount IS NULL OR v_cash_amount <= 0 OR v_cash_amount > 1000000 THEN
      RAISE EXCEPTION 'Cash amount in currency must be between 0.01 and 1000000'
        USING ERRCODE = '23514';
    END IF;
    IF v_currency = 'MAD' AND v_cash_amount <> p_amount_mad THEN
      RAISE EXCEPTION 'For MAD cash, original and booked MAD amounts must match'
        USING ERRCODE = '23514';
    END IF;
  ELSIF p_method = 'TRANSFER' THEN
    IF p_bank_name IS NULL OR NOT EXISTS (
      SELECT 1 FROM bank WHERE bank_name = p_bank_name
    ) THEN
      RAISE EXCEPTION 'Pick a bank from the list'
        USING ERRCODE = '23514';
    END IF;
    IF p_transfer_ref IS NULL OR p_transfer_ref !~ '^[A-Za-z0-9-]{4,80}$' THEN
      RAISE EXCEPTION 'Enter a valid transfer reference'
        USING ERRCODE = '23514';
    END IF;
  ELSE
    RAISE EXCEPTION 'Use CARD, CASH, or TRANSFER' USING ERRCODE = '23514';
  END IF;

  INSERT INTO payment (res_id, amount_mad, payment_method)
  VALUES (p_res_id, p_amount_mad, p_method)
  RETURNING payment_id INTO v_payment_id;

  IF p_method = 'CARD' THEN
    INSERT INTO card_payment (payment_id, card_brand, card_last4, auth_code)
    VALUES (v_payment_id, p_card_brand, p_card_last4, p_auth_code);
  ELSIF p_method = 'CASH' THEN
    INSERT INTO cash_payment (
      payment_id, currency_code, amount_in_currency, receipt_no
    )
    VALUES (v_payment_id, v_currency, v_cash_amount, p_receipt_no);
  ELSE
    INSERT INTO transfer_payment (payment_id, bank_name, transfer_ref)
    VALUES (v_payment_id, p_bank_name, p_transfer_ref);
  END IF;

  RETURN v_payment_id;
END;
$$;

DROP FUNCTION IF EXISTS create_reservation(integer, date, date, varchar, integer, integer);

CREATE OR REPLACE FUNCTION create_reservation(
    p_guest_id integer,
    p_check_in date,
    p_check_out date,
    p_channel varchar,
    p_room_ids integer[],
    p_guest_counts integer[]
)
RETURNS integer
LANGUAGE plpgsql
SET search_path TO myriad, pg_catalog
AS $$
DECLARE
  v_res_id integer;
  v_booking_date date;
  v_rate numeric;
  v_room_no varchar;
  v_room_id integer;
  v_guests integer;
  i integer;
BEGIN
  IF p_room_ids IS NULL OR cardinality(p_room_ids) < 1 THEN
    RAISE EXCEPTION 'Pick at least one room' USING ERRCODE = '23514';
  END IF;

  IF cardinality(p_room_ids) <> cardinality(p_guest_counts) THEN
    RAISE EXCEPTION 'Each room needs a guest count' USING ERRCODE = '23514';
  END IF;

  IF (
    SELECT COUNT(DISTINCT x) FROM unnest(p_room_ids) AS x
  ) <> cardinality(p_room_ids) THEN
    RAISE EXCEPTION 'Do not pick the same room twice' USING ERRCODE = '23514';
  END IF;

  PERFORM lock_booking_writes();

  FOR i IN 1 .. cardinality(p_room_ids) LOOP
    v_room_id := p_room_ids[i];
    v_guests := p_guest_counts[i];

    SELECT room_no INTO v_room_no
    FROM room
    WHERE room_id = v_room_id;

    IF NOT FOUND THEN
      RAISE EXCEPTION 'Room % does not exist.', v_room_id
        USING ERRCODE = '23503';
    END IF;

    IF EXISTS (
      SELECT 1
      FROM room_reservation rr
      JOIN reservation r ON r.res_id = rr.res_id
      WHERE rr.room_id = v_room_id
        AND reservation_holds_room(r.status, r.hold_until)
        AND r.check_in_date  < p_check_out
        AND r.check_out_date > p_check_in
    ) THEN
      RAISE EXCEPTION 'Room % is held by an overlapping reservation.', v_room_no
        USING ERRCODE = '23P01';
    END IF;
  END LOOP;

  INSERT INTO reservation (
    guest_id, check_in_date, check_out_date, channel, hold_until
  )
  VALUES (
    p_guest_id,
    p_check_in,
    p_check_out,
    p_channel,
    clock_timestamp() + make_interval(mins => pending_hold_minutes())
  )
  RETURNING res_id, booking_date INTO v_res_id, v_booking_date;

  FOR i IN 1 .. cardinality(p_room_ids) LOOP
    v_room_id := p_room_ids[i];
    v_guests := p_guest_counts[i];

    SELECT rate_for_date(r.room_type_id, v_booking_date)
      INTO v_rate
    FROM room r
    WHERE r.room_id = v_room_id;

    IF v_rate IS NULL THEN
      RAISE EXCEPTION 'No rate for room % on the booking date', v_room_id
        USING ERRCODE = 'P0001';
    END IF;

    INSERT INTO room_reservation (
      res_id, room_id, num_guests, agreed_rate_mad
    )
    VALUES (v_res_id, v_room_id, v_guests, v_rate);
  END LOOP;

  RETURN v_res_id;
END;
$$;

DROP FUNCTION IF EXISTS add_guest(varchar, varchar, varchar, varchar);

CREATE OR REPLACE FUNCTION add_guest(
    p_first_name varchar,
    p_last_name varchar,
    p_email varchar DEFAULT NULL,
    p_phone varchar DEFAULT NULL,
    p_nationality varchar DEFAULT NULL,
    p_id_doc_number varchar DEFAULT NULL
)
RETURNS integer
LANGUAGE sql
SET search_path TO myriad, pg_catalog
AS $$
  INSERT INTO guest (
    first_name, last_name, email, phone, nationality, id_doc_number
  )
  VALUES (
    p_first_name,
    p_last_name,
    NULLIF(btrim(p_email), ''),
    NULLIF(btrim(p_phone), ''),
    NULLIF(btrim(p_nationality), ''),
    NULLIF(btrim(p_id_doc_number), '')
  )
  RETURNING guest_id;
$$;

CREATE OR REPLACE FUNCTION assert_room_type_inventory(p_room_type_id integer)
RETURNS void
LANGUAGE plpgsql
SET search_path TO myriad, pg_catalog
AS $$
DECLARE
  v_capacity smallint;
  v_first_booking_date date;
  v_over_capacity_room varchar;
BEGIN
  SELECT max_occupancy INTO v_capacity FROM room_type WHERE room_type_id = p_room_type_id;
  IF NOT FOUND THEN
    RETURN;
  END IF;

  IF NOT EXISTS (SELECT 1 FROM room WHERE room_type_id = p_room_type_id) THEN
    RAISE EXCEPTION 'Room type % needs at least one physical room.', p_room_type_id
      USING ERRCODE = '23514';
  END IF;

  SELECT LEAST(business_today(), min(b.booking_date)) INTO v_first_booking_date
  FROM room r
  JOIN room_reservation rr ON rr.room_id = r.room_id
  JOIN reservation b ON b.res_id = rr.res_id
  WHERE r.room_type_id = p_room_type_id;

  IF rate_for_date(p_room_type_id, v_first_booking_date) IS NULL THEN
    RAISE EXCEPTION 'Room type % needs a rate effective on or before %.',
      p_room_type_id, v_first_booking_date
      USING ERRCODE = '23514';
  END IF;

  SELECT r.room_no INTO v_over_capacity_room
  FROM room r
  JOIN room_reservation rr ON rr.room_id = r.room_id
  WHERE r.room_type_id = p_room_type_id AND rr.num_guests > v_capacity
  ORDER BY r.room_no
  LIMIT 1;
  IF FOUND THEN
    RAISE EXCEPTION 'Room % has an allocation above the room type capacity of %.',
      v_over_capacity_room, v_capacity
      USING ERRCODE = '23514';
  END IF;
END;
$$;

CREATE OR REPLACE FUNCTION trg_room_type_inventory()
RETURNS trigger
LANGUAGE plpgsql
SET search_path TO myriad, pg_catalog
AS $$
BEGIN
  IF TG_TABLE_NAME = 'room_type' THEN
    PERFORM assert_room_type_inventory(NEW.room_type_id);
  ELSE
    PERFORM assert_room_type_inventory(OLD.room_type_id);
    IF TG_OP = 'UPDATE' AND OLD.room_type_id <> NEW.room_type_id THEN
      PERFORM assert_room_type_inventory(NEW.room_type_id);
    END IF;
  END IF;
  RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS room_type_needs_inventory ON room_type;
CREATE CONSTRAINT TRIGGER room_type_needs_inventory
  AFTER INSERT OR UPDATE OF room_type_id, max_occupancy ON room_type
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION trg_room_type_inventory();

DROP TRIGGER IF EXISTS room_keeps_inventory ON room;
CREATE CONSTRAINT TRIGGER room_keeps_inventory
  AFTER DELETE OR UPDATE OF room_type_id ON room
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION trg_room_type_inventory();

DROP TRIGGER IF EXISTS rate_keeps_inventory ON room_rate;
CREATE CONSTRAINT TRIGGER rate_keeps_inventory
  AFTER DELETE OR UPDATE OF room_type_id, rate_start_date ON room_rate
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION trg_room_type_inventory();

-- Validate existing records when these rules are applied to an installed database.
DO $$
DECLARE
  v_res_id integer;
  v_payment_id integer;
BEGIN
  SELECT payment_id INTO v_payment_id FROM payment
  WHERE payment_date > business_today() ORDER BY payment_id LIMIT 1;
  IF FOUND THEN
    RAISE EXCEPTION 'Payment % is recorded as received on a future date.', v_payment_id
      USING ERRCODE = '23514';
  END IF;

  SELECT res_id INTO v_res_id
  FROM reservation
  WHERE status = 'pending' AND hold_until IS NOT NULL
    AND (NOT isfinite(hold_until)
         OR hold_until > clock_timestamp() + make_interval(mins => pending_hold_minutes()))
  ORDER BY res_id LIMIT 1;
  IF FOUND THEN
    RAISE EXCEPTION 'Reservation % has a pending hold beyond the % minute limit.',
      v_res_id, pending_hold_minutes() USING ERRCODE = '23514';
  END IF;

  PERFORM assert_room_type_inventory(room_type_id) FROM room_type;
  PERFORM assert_reservation_ready(res_id) FROM reservation;
  PERFORM assert_payment_hierarchy(payment_id) FROM payment;
END;
$$;

COMMIT;
