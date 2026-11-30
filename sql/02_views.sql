-- MyRiad — calculations reception needs (draft 1)
-- Run after 01_schema.sql:
--   psql -X -v ON_ERROR_STOP=1 -d myriad -f sql/02_views.sql

BEGIN;
SET LOCAL search_path TO myriad, pg_catalog;

-- Catalogue rate effective on a given date (Rule 6).
CREATE OR REPLACE FUNCTION rate_for_date(p_room_type_id integer, p_date date)
RETURNS numeric
LANGUAGE sql
STABLE
SET search_path TO myriad, pg_catalog
AS $$
  SELECT nightly_rate_mad
  FROM room_rate
  WHERE room_type_id = p_room_type_id
    AND rate_start_date <= p_date
  ORDER BY rate_start_date DESC
  LIMIT 1;
$$;

-- Charge vs payments for each booking (Rules 7, 10).
-- Room totals and payment totals are aggregated separately so a multi-room
-- stay does not multiply payment rows (classic fan-out trap).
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
    totals.*,
    CEIL(charge_mad * 30) / 100 AS deposit_required_mad,
    GREATEST(charge_mad - paid_mad, 0) AS balance_due_mad,
    GREATEST(paid_mad - charge_mad, 0) AS credit_mad
FROM totals;

-- Hard query from Part 4/5: rooms free for EVERY night of a requested stay.
-- Occupied nights are [check_in, check_out) — same-day turnover is allowed.
-- Only confirmed and checked-in bookings block a room (Rule 5).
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
      rate_for_date(rt.room_type_id, business_today()) AS nightly_rate_mad
  FROM room rm
  JOIN room_type rt ON rt.room_type_id = rm.room_type_id
  WHERE (p_room_type_id IS NULL OR rm.room_type_id = p_room_type_id)
    AND p_check_out > p_check_in
    AND NOT EXISTS (
      SELECT 1
      FROM room_reservation rr
      JOIN reservation r ON r.res_id = rr.res_id
      WHERE rr.room_id = rm.room_id
        AND r.status IN ('confirmed', 'checked-in')
        AND r.check_in_date  < p_check_out
        AND r.check_out_date > p_check_in
    )
  ORDER BY rm.room_no;
$$;

-- Confirmed arrivals still expected on a given day.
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

COMMIT;
