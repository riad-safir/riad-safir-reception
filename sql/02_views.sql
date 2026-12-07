BEGIN;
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

COMMIT;
