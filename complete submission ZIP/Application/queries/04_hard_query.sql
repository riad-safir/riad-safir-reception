-- For every guest with bookings, what are the total accommodation charges, receipts and outstanding balances?
SET search_path TO myriad, pg_catalog;
WITH charges AS (
  SELECT res_id, SUM(agreed_rate_mad) AS nightly_total
  FROM room_reservation GROUP BY res_id
), receipts AS (
  SELECT res_id, SUM(amount_mad) AS paid
  FROM payment GROUP BY res_id
)
SELECT g.guest_id, g.first_name || ' ' || g.last_name AS guest,
       COUNT(*) AS bookings,
       SUM((r.check_out_date-r.check_in_date)*c.nightly_total) AS charge_mad,
       SUM(COALESCE(p.paid,0)) AS paid_mad,
       SUM(GREATEST((r.check_out_date-r.check_in_date)*c.nightly_total
                    -COALESCE(p.paid,0),0)) AS due_mad
FROM guest g JOIN reservation r USING(guest_id)
JOIN charges c USING(res_id) LEFT JOIN receipts p USING(res_id)
WHERE r.status <> 'cancelled'
GROUP BY g.guest_id,g.first_name,g.last_name
ORDER BY due_mad DESC,g.guest_id;
