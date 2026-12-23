-- Q4, the hard one. From June to November 2026, how did each room type do?
-- Nights sold, occupancy, room revenue and the average price per night.
-- Only nights inside the period count, so a stay that runs into December
-- adds just its November nights.
WITH sold AS (
    SELECT rm.room_type_id,
           SUM(LEAST(r.check_out_date, DATE '2026-12-01')
               - GREATEST(r.check_in_date, DATE '2026-06-01'))          AS nights_sold,
           SUM((LEAST(r.check_out_date, DATE '2026-12-01')
                - GREATEST(r.check_in_date, DATE '2026-06-01')) * rr.agreed_rate_mad) AS revenue_mad
    FROM reservation r
    JOIN room_reservation rr ON rr.res_id = r.res_id
    JOIN room rm             ON rm.room_id = rr.room_id
    WHERE r.status = 'checked-out'
      AND r.check_in_date  < DATE '2026-12-01'
      AND r.check_out_date > DATE '2026-06-01'
    GROUP BY rm.room_type_id
),
stock AS (
    SELECT room_type_id, COUNT(*) AS rooms
    FROM room
    GROUP BY room_type_id
)
SELECT t.type_name,
       stock.rooms,
       COALESCE(sold.nights_sold, 0)                                       AS nights_sold,
       ROUND(100.0 * COALESCE(sold.nights_sold, 0)
             / (stock.rooms * (DATE '2026-12-01' - DATE '2026-06-01')), 1) AS occupancy_pct,
       COALESCE(sold.revenue_mad, 0)                                       AS revenue_mad,
       ROUND(sold.revenue_mad / NULLIF(sold.nights_sold, 0), 2)            AS avg_night_mad
FROM room_type t
JOIN stock     ON stock.room_type_id = t.room_type_id
LEFT JOIN sold ON sold.room_type_id = t.room_type_id
ORDER BY revenue_mad DESC;
