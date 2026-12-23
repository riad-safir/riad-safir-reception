-- Q2 (Part 5, question 2). How much does the lead guest still owe on
-- reservation 158 (Amine Bennani, two Double Rooms, arriving today)?
-- Room prices and payments are summed in two separate subqueries. Joining
-- them first would repeat each payment once per room and double the total.
SELECT r.res_id,
       g.first_name || ' ' || g.last_name                       AS lead_guest,
       r.check_out_date - r.check_in_date                       AS nights,
       rooms.per_night                                          AS per_night_mad,
       (r.check_out_date - r.check_in_date) * rooms.per_night  AS charge_mad,
       COALESCE(paid.total, 0)                                  AS paid_mad,
       GREATEST((r.check_out_date - r.check_in_date) * rooms.per_night
                - COALESCE(paid.total, 0), 0)                   AS still_owed_mad,
       -- Part 5: money paid above the charge is a credit for the guest
       GREATEST(COALESCE(paid.total, 0)
                - (r.check_out_date - r.check_in_date) * rooms.per_night, 0.00) AS credit_mad
FROM reservation r
JOIN guest g ON g.guest_id = r.guest_id
JOIN (SELECT res_id, SUM(agreed_rate_mad) AS per_night
      FROM room_reservation
      GROUP BY res_id) rooms ON rooms.res_id = r.res_id
LEFT JOIN (SELECT res_id, SUM(amount_mad) AS total
           FROM payment
           GROUP BY res_id) paid ON paid.res_id = r.res_id
WHERE r.res_id = 158;
