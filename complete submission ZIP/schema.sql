-- CSC3326 Part 6 - MyRiad / Riad Safir Marrakech
-- Soulaymane Alahiane 158002; Jihad El Hajji Anouar 158753; Hafsa El Mahfoudy 158085.
-- PostgreSQL 18; also uses features available in PostgreSQL 14+.
-- Run on a dedicated project database. Clears only the two MyRiad schemas.
-- This file creates all tables, views, functions and transactional constraints.
-- Then execute data.sql. No psql-specific commands: both files work in pgAdmin.
-- AI: Claude helped the original design; OpenAI Codex assisted implementation,
-- review, packaging and verification. Team members must review and explain it.
BEGIN;
DROP SCHEMA IF EXISTS myriad_internal CASCADE;
DROP SCHEMA IF EXISTS myriad CASCADE;
CREATE SCHEMA IF NOT EXISTS myriad;
SET LOCAL search_path TO myriad, pg_catalog;

CREATE OR REPLACE FUNCTION business_today()
RETURNS date
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
  SELECT (CURRENT_TIMESTAMP AT TIME ZONE 'Africa/Casablanca')::date;
$$;

-- R1: guest_id identifies the lead guest; names are mandatory; contacts are optional.
CREATE TABLE guest (
    guest_id      integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    first_name    varchar(80)  NOT NULL CHECK (btrim(first_name) <> ''),
    last_name     varchar(80)  NOT NULL CHECK (btrim(last_name) <> ''),
    email         varchar(254),
    phone         varchar(40),
    nationality   varchar(80),
    id_doc_number varchar(40)
);

-- R3, R9: each category has a positive integer capacity; Double Room capacity is two.
CREATE TABLE room_type (
    room_type_id  integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    type_name     varchar(80)  NOT NULL UNIQUE CHECK (btrim(type_name) <> ''),
    bed_config    varchar(100) NOT NULL CHECK (btrim(bed_config) <> ''),
    max_occupancy smallint     NOT NULL CHECK (max_occupancy > 0),
    has_balcony   boolean      NOT NULL DEFAULT FALSE,
    description   text,
    CONSTRAINT double_room_capacity
      CHECK (lower(btrim(type_name)) <> 'double room' OR max_occupancy = 2)
);

-- R3: a physical room has exactly one type. room_no is a unique alternate key.
CREATE TABLE room (
    room_id      integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    room_type_id integer NOT NULL
                 -- RESTRICT: retain referenced room_type records and stable identifiers.
                 REFERENCES room_type (room_type_id)
                 ON UPDATE RESTRICT ON DELETE RESTRICT,
    room_no      varchar(12) NOT NULL UNIQUE CHECK (btrim(room_no) <> ''),
    room_name    varchar(80),
    floor_level  smallint
);

-- R6: one positive effective price per room type and start date.
CREATE TABLE room_rate (
    room_type_id     integer NOT NULL
                     -- RESTRICT: retain referenced room_type records and stable identifiers.
                     REFERENCES room_type (room_type_id)
                     ON UPDATE RESTRICT ON DELETE RESTRICT,
    rate_start_date  date NOT NULL CHECK (isfinite(rate_start_date)),
    nightly_rate_mad numeric(10, 2) NOT NULL
                     CHECK (nightly_rate_mad > 0),
    PRIMARY KEY (room_type_id, rate_start_date)
);

-- R1, R4, R10: one guest; mandatory shared stay dates; allowed current statuses.
CREATE TABLE reservation (
    res_id           integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    guest_id         integer NOT NULL
                     -- RESTRICT: retain referenced guest records and stable identifiers.
                     REFERENCES guest (guest_id)
                     ON UPDATE RESTRICT ON DELETE RESTRICT,
    booking_date     date NOT NULL DEFAULT business_today()
                     CHECK (isfinite(booking_date)),
    check_in_date    date NOT NULL CHECK (isfinite(check_in_date)),
    check_out_date   date NOT NULL CHECK (isfinite(check_out_date)),
    status           varchar(12) NOT NULL DEFAULT 'pending'
                     CHECK (status IN (
                       'pending', 'confirmed', 'checked-in',
                       'checked-out', 'cancelled'
                     )),
    channel          varchar(60) NOT NULL CHECK (btrim(channel) <> ''),
    special_requests text,
    hold_until       timestamptz,
    CONSTRAINT reservation_stay_dates CHECK (check_out_date > check_in_date),
    CONSTRAINT booking_before_stay    CHECK (booking_date <= check_in_date)
);

-- R2, R6, R9: unique reservation/room pair; positive count and agreed price.
CREATE TABLE room_reservation (
    res_id          integer NOT NULL
                    -- RESTRICT: retain referenced reservation records and stable identifiers.
                    REFERENCES reservation (res_id)
                    ON UPDATE RESTRICT ON DELETE RESTRICT,
    room_id         integer NOT NULL
                    -- RESTRICT: retain referenced room records and stable identifiers.
                    REFERENCES room (room_id)
                    ON UPDATE RESTRICT ON DELETE RESTRICT,
    num_guests      smallint NOT NULL CHECK (num_guests > 0),
    agreed_rate_mad numeric(10, 2) NOT NULL CHECK (agreed_rate_mad > 0),
    PRIMARY KEY (res_id, room_id)
);

-- R8 support: controlled list of card brands used by the demonstration.
CREATE TABLE card_brand (
    brand_name varchar(40) PRIMARY KEY
               CHECK (btrim(brand_name) <> '')
);

-- R8 support: controlled list of banks used by transfer receipts.
CREATE TABLE bank (
    bank_name varchar(80) PRIMARY KEY
              CHECK (btrim(bank_name) <> '')
);

-- R7, R8: each positive MAD receipt belongs to one reservation and one method.
CREATE TABLE payment (
    payment_id     integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    res_id         integer NOT NULL
                   -- RESTRICT: retain referenced reservation records and stable identifiers.
                   REFERENCES reservation (res_id)
                   ON UPDATE RESTRICT ON DELETE RESTRICT,
    payment_date   date NOT NULL DEFAULT business_today()
                   CHECK (isfinite(payment_date)),
    amount_mad     numeric(10, 2) NOT NULL
                   CHECK (amount_mad > 0 AND amount_mad <= 1000000),
    payment_method varchar(8) NOT NULL
                   CHECK (payment_method IN ('CARD', 'CASH', 'TRANSFER'))
);

-- R8a: inherited PK/FK permits at most one card subtype per payment.
CREATE TABLE card_payment (
    payment_id integer PRIMARY KEY
               -- RESTRICT: retain referenced payment records and stable identifiers.
               REFERENCES payment (payment_id)
               ON UPDATE RESTRICT ON DELETE RESTRICT,
    card_brand varchar(40) NOT NULL
               -- RESTRICT: retain referenced card_brand records and stable identifiers.
               REFERENCES card_brand (brand_name)
               ON UPDATE RESTRICT ON DELETE RESTRICT,
    card_last4 varchar(4)  NOT NULL
               CHECK (card_last4 ~ '^[0-9]{4}$'),
    auth_code  varchar(40) NOT NULL
               CHECK (auth_code ~ '^[A-Za-z0-9-]{4,40}$')
);

-- R8b: inherited PK/FK; cash is MAD or EUR with a positive original amount.
CREATE TABLE cash_payment (
    payment_id         integer PRIMARY KEY
                       -- RESTRICT: retain referenced payment records and stable identifiers.
                       REFERENCES payment (payment_id)
                       ON UPDATE RESTRICT ON DELETE RESTRICT,
    currency_code      varchar(3) NOT NULL DEFAULT 'MAD'
                       CHECK (currency_code IN ('MAD', 'EUR')),
    amount_in_currency numeric(10, 2) NOT NULL
                       CHECK (amount_in_currency > 0 AND amount_in_currency <= 1000000),
    receipt_no         varchar(40) NOT NULL
                       CHECK (receipt_no ~ '^[A-Za-z0-9-]{3,40}$')
);

-- R8c: inherited PK/FK permits at most one transfer subtype per payment.
CREATE TABLE transfer_payment (
    payment_id   integer PRIMARY KEY
                 -- RESTRICT: retain referenced payment records and stable identifiers.
                 REFERENCES payment (payment_id)
                 ON UPDATE RESTRICT ON DELETE RESTRICT,
    bank_name    varchar(80) NOT NULL
                 -- RESTRICT: retain referenced bank records and stable identifiers.
                 REFERENCES bank (bank_name)
                 ON UPDATE RESTRICT ON DELETE RESTRICT,
    transfer_ref varchar(80) NOT NULL
                 CHECK (transfer_ref ~ '^[A-Za-z0-9-]{4,80}$')
);

CREATE INDEX room_by_type                 ON room (room_type_id);
CREATE INDEX reservation_by_guest         ON reservation (guest_id);
CREATE INDEX reservation_by_status_dates  ON reservation (status, check_in_date, check_out_date);
CREATE INDEX allocation_by_room           ON room_reservation (room_id);
CREATE INDEX payment_by_reservation       ON payment (res_id);

SET LOCAL search_path TO myriad, pg_catalog;

ALTER TABLE reservation
  ADD COLUMN IF NOT EXISTS hold_until timestamptz;

CREATE OR REPLACE FUNCTION rate_for_date(p_room_type_id integer, p_date date)
RETURNS numeric
LANGUAGE sql
STABLE
SET search_path TO myriad, pg_catalog
AS $$
  SELECT nightly_rate_mad
  FROM myriad.room_rate
  WHERE room_type_id = p_room_type_id
    AND rate_start_date <= p_date
  ORDER BY rate_start_date DESC
  LIMIT 1;
$$;

CREATE OR REPLACE VIEW reservation_financials AS
WITH room_charges AS (
    SELECT
        res_id,
        COUNT(*)::integer AS room_count,
        SUM(agreed_rate_mad) AS per_night
    FROM room_reservation
    GROUP BY res_id
),
receipts AS (
    SELECT
        res_id,
        SUM(amount_mad) AS amount_paid_mad
    FROM payment
    GROUP BY res_id
),
totals AS (
    SELECT
        r.res_id,
        (r.check_out_date - r.check_in_date) AS nights,
        COALESCE(c.room_count, 0) AS room_count,
        (r.check_out_date - r.check_in_date) * COALESCE(c.per_night, 0) AS charge_mad,
        COALESCE(p.amount_paid_mad, 0) AS paid_mad
    FROM reservation r
    LEFT JOIN room_charges c USING (res_id)
    LEFT JOIN receipts p USING (res_id)
)
SELECT
    totals.res_id,
    totals.nights,
    totals.room_count,
    ROUND(totals.charge_mad, 2) AS charge_mad,
    ROUND(totals.paid_mad, 2) AS paid_mad,
    ROUND(CEIL(totals.charge_mad * 30) / 100, 2) AS deposit_required_mad,
    ROUND(GREATEST(totals.charge_mad - totals.paid_mad, 0), 2) AS balance_due_mad,
    ROUND(GREATEST(totals.paid_mad - totals.charge_mad, 0), 2) AS credit_mad
FROM totals;

CREATE OR REPLACE FUNCTION pending_hold_minutes()
RETURNS integer
LANGUAGE sql
IMMUTABLE
AS $$
  SELECT 15;
$$;

CREATE OR REPLACE FUNCTION reservation_holds_room(
    p_status varchar,
    p_hold_until timestamptz
)
RETURNS boolean
LANGUAGE sql
STABLE
AS $$
  SELECT
       p_status IN ('confirmed', 'checked-in')
    OR (
         p_status = 'pending'
     AND p_hold_until IS NOT NULL
     AND p_hold_until > clock_timestamp()
    );
$$;

CREATE OR REPLACE FUNCTION rooms_available(
    p_check_in  date,
    p_check_out date,
    p_room_type_id integer DEFAULT NULL
)
RETURNS TABLE (
    room_id integer,
    room_no varchar,
    room_type_id integer,
    type_name varchar,
    max_occupancy smallint,
    nightly_rate_mad numeric
)
LANGUAGE sql
STABLE
SET search_path TO myriad, pg_catalog
AS $$
  SELECT
      rm.room_id,
      rm.room_no,
      rt.room_type_id,
      rt.type_name,
      rt.max_occupancy,
      price.nightly_rate_mad
  FROM room rm
  JOIN room_type rt ON rt.room_type_id = rm.room_type_id
  JOIN LATERAL (
    SELECT rate_for_date(rt.room_type_id, business_today()) AS nightly_rate_mad
  ) price ON price.nightly_rate_mad IS NOT NULL
  WHERE (p_room_type_id IS NULL OR rm.room_type_id = p_room_type_id)
    AND p_check_out > p_check_in
    AND NOT EXISTS (
      SELECT 1
      FROM room_reservation rr
      JOIN reservation r ON r.res_id = rr.res_id
      WHERE rr.room_id = rm.room_id
        AND reservation_holds_room(r.status, r.hold_until)
        AND r.check_in_date  < p_check_out
        AND r.check_out_date > p_check_in
    )
  ORDER BY rm.room_no;
$$;

CREATE OR REPLACE FUNCTION expected_arrivals(p_date date DEFAULT business_today())
RETURNS TABLE (
    res_id integer,
    guest_name text,
    check_in_date date,
    check_out_date date,
    room_nos text,
    balance_due_mad numeric
)
LANGUAGE sql
STABLE
SET search_path TO myriad, pg_catalog
AS $$
  SELECT
      r.res_id,
      g.first_name || ' ' || g.last_name AS guest_name,
      r.check_in_date,
      r.check_out_date,
      string_agg(rm.room_no, ', ' ORDER BY rm.room_no) AS room_nos,
      f.balance_due_mad
  FROM reservation r
  JOIN guest g ON g.guest_id = r.guest_id
  JOIN room_reservation rr ON rr.res_id = r.res_id
  JOIN room rm ON rm.room_id = rr.room_id
  JOIN reservation_financials f ON f.res_id = r.res_id
  WHERE r.status = 'confirmed'
    AND r.check_in_date = p_date
  GROUP BY r.res_id, g.first_name, g.last_name, r.check_in_date, r.check_out_date, f.balance_due_mad
  ORDER BY r.res_id;
$$;

DROP VIEW IF EXISTS open_bookings;
DROP VIEW IF EXISTS reservation_list;
DROP VIEW IF EXISTS guest_options;
DROP VIEW IF EXISTS room_options;
DROP FUNCTION IF EXISTS booking_detail(integer);
DROP FUNCTION IF EXISTS booking_rooms(integer);
DROP FUNCTION IF EXISTS booking_payments(integer);

DROP VIEW IF EXISTS active_reservations;
DROP VIEW IF EXISTS reservation_summary;

CREATE OR REPLACE VIEW active_reservations AS
SELECT
    r.res_id,
    r.status,
    g.first_name || ' ' || g.last_name AS guest_name,
    f.balance_due_mad,
    (r.status = 'pending'
     AND NOT reservation_holds_room(r.status, r.hold_until)) AS hold_expired
FROM reservation r
JOIN guest g ON g.guest_id = r.guest_id
JOIN reservation_financials f ON f.res_id = r.res_id
WHERE r.status IN ('pending', 'confirmed', 'checked-in');

CREATE OR REPLACE VIEW reservation_summary AS
SELECT
    r.res_id,
    r.status,
    r.check_in_date,
    r.check_out_date,
    r.channel,
    r.hold_until,
    g.first_name || ' ' || g.last_name AS guest_name,
    f.charge_mad,
    f.paid_mad,
    f.balance_due_mad,
    (r.status = 'pending'
     AND NOT reservation_holds_room(r.status, r.hold_until)) AS hold_expired
FROM reservation r
JOIN guest g ON g.guest_id = r.guest_id
JOIN reservation_financials f ON f.res_id = r.res_id;

CREATE OR REPLACE VIEW guest_directory AS
SELECT guest_id, first_name, last_name
FROM guest;

DROP VIEW IF EXISTS room_directory;

CREATE OR REPLACE VIEW room_directory AS
SELECT r.room_id, r.room_no, t.type_name, t.max_occupancy
FROM room r
JOIN room_type t ON t.room_type_id = r.room_type_id;

DROP FUNCTION IF EXISTS reservation_detail(integer);

CREATE OR REPLACE FUNCTION reservation_detail(p_res_id integer)
RETURNS TABLE (
    res_id integer,
    guest_id integer,
    booking_date date,
    check_in_date date,
    check_out_date date,
    status varchar,
    channel varchar,
    special_requests text,
    hold_until timestamptz,
    guest_name text,
    nights integer,
    room_count integer,
    charge_mad numeric,
    paid_mad numeric,
    deposit_required_mad numeric,
    balance_due_mad numeric,
    hold_expired boolean
)
LANGUAGE sql
STABLE
SET search_path TO myriad, pg_catalog
AS $$
  SELECT
      r.res_id,
      r.guest_id,
      r.booking_date,
      r.check_in_date,
      r.check_out_date,
      r.status,
      r.channel,
      r.special_requests,
      r.hold_until,
      g.first_name || ' ' || g.last_name AS guest_name,
      f.nights,
      f.room_count,
      f.charge_mad,
      f.paid_mad,
      f.deposit_required_mad,
      f.balance_due_mad,
      (r.status = 'pending'
       AND NOT reservation_holds_room(r.status, r.hold_until)) AS hold_expired
  FROM reservation r
  JOIN guest g ON g.guest_id = r.guest_id
  JOIN reservation_financials f ON f.res_id = r.res_id
  WHERE r.res_id = p_res_id;
$$;

CREATE OR REPLACE FUNCTION reservation_rooms(p_res_id integer)
RETURNS TABLE (
    room_no varchar,
    num_guests smallint,
    agreed_rate_mad numeric
)
LANGUAGE sql
STABLE
SET search_path TO myriad, pg_catalog
AS $$
  SELECT rm.room_no, rr.num_guests, rr.agreed_rate_mad
  FROM room_reservation rr
  JOIN room rm ON rm.room_id = rr.room_id
  WHERE rr.res_id = p_res_id
  ORDER BY rm.room_no;
$$;

DROP FUNCTION IF EXISTS reservation_payments(integer);

CREATE OR REPLACE FUNCTION reservation_payments(p_res_id integer)
RETURNS TABLE (
    payment_id integer,
    payment_date date,
    amount_mad numeric,
    payment_method varchar,
    currency_code varchar,
    amount_in_currency numeric
)
LANGUAGE sql
STABLE
SET search_path TO myriad, pg_catalog
AS $$
  SELECT p.payment_id, p.payment_date, p.amount_mad, p.payment_method,
         c.currency_code, c.amount_in_currency
  FROM payment p
  LEFT JOIN cash_payment c ON c.payment_id = p.payment_id
  WHERE p.res_id = p_res_id
  ORDER BY p.payment_id;
$$;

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
    -- CASCADE: this internal price copy has no purpose after its reservation is deleted.
    REFERENCES reservation (res_id) ON UPDATE RESTRICT ON DELETE CASCADE,
  ADD CONSTRAINT agreed_room_rate_room_id_fkey FOREIGN KEY (room_id)
    -- CASCADE: remove only the internal copy when its physical room is deleted.
    REFERENCES room (room_id) ON UPDATE RESTRICT ON DELETE CASCADE;
INSERT INTO myriad_internal.agreed_room_rate (res_id, room_id, agreed_rate_mad)
SELECT res_id, room_id, agreed_rate_mad FROM room_reservation
ON CONFLICT (res_id, room_id) DO NOTHING;

-- R9: compare the allocation count with its room type capacity.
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

-- R5: reject intersecting [check-in, check-out) held allocations.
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

-- R2: every reservation retains at least one allocated room at commit.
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

-- R8: exactly one subtype overall and it matches payment_method.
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

-- R2, R5, R10: room existence, overlap, 30% deposit and full check-in balance.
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

-- R6, R10: immutable booking date and permitted status transitions.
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

-- R6, R9: freeze the booking-date price and validate occupancy.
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

-- R7, R8: insert the payment and its matching subtype in one transaction.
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

-- R1, R2, R4, R5, R6, R9: create a complete booking atomically.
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

-- R3, R6, R9: a category needs rooms, historical rate coverage and valid capacity.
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
