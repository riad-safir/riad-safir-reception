-- How much does the lead guest still owe on reservation 1?
SET search_path TO myriad, pg_catalog;
WITH charges AS (
  SELECT res_id, SUM(agreed_rate_mad) AS nightly_total
  FROM room_reservation GROUP BY res_id
), receipts AS (
  SELECT res_id, SUM(amount_mad) AS paid
  FROM payment GROUP BY res_id
)
SELECT r.res_id, g.first_name || ' ' || g.last_name AS lead_guest,
       (r.check_out_date-r.check_in_date)*c.nightly_total AS charge_mad,
       COALESCE(p.paid,0) AS paid_mad,
       GREATEST((r.check_out_date-r.check_in_date)*c.nightly_total
                - COALESCE(p.paid,0),0) AS balance_due_mad
FROM reservation r JOIN guest g USING(guest_id)
JOIN charges c USING(res_id) LEFT JOIN receipts p USING(res_id)
WHERE r.res_id = 1;
