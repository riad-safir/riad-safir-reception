-- Q3 (Part 5, question 3). Which confirmed guests are expected to check in
-- today, and in which rooms?
-- Guests already checked in are left out: reception has nothing to do for them.
SELECT r.res_id,
       g.first_name || ' ' || g.last_name                       AS lead_guest,
       g.phone,
       string_agg(rm.room_no || ' ' || rt.type_name, ', ' ORDER BY rm.room_no) AS rooms,
       SUM(rr.num_guests)                                       AS people,
       r.special_requests
FROM reservation r
JOIN guest g             ON g.guest_id = r.guest_id
JOIN room_reservation rr ON rr.res_id = r.res_id
JOIN room rm             ON rm.room_id = rr.room_id
JOIN room_type rt        ON rt.room_type_id = rm.room_type_id
WHERE r.status = 'confirmed'
  AND r.check_in_date = CURRENT_DATE
GROUP BY r.res_id, g.first_name, g.last_name, g.phone, r.special_requests
ORDER BY r.res_id;
