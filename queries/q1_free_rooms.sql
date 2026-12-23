-- Q1 (Part 5, question 1). Which Double Rooms are free for every night of a
-- stay from today to the day after tomorrow?
-- A room is taken if a booking that holds it starts before our check-out
-- and ends after our check-in. Rooms with no booking at all are kept.
SELECT rm.room_no,
       rm.room_name,
       rt.type_name,
       rate_for_date(rt.room_type_id, CURRENT_DATE) AS nightly_rate_mad
FROM room rm
JOIN room_type rt ON rt.room_type_id = rm.room_type_id
WHERE rt.type_name = 'Double Room'
  AND NOT EXISTS (
        SELECT 1
        FROM room_reservation rr
        JOIN reservation r ON r.res_id = rr.res_id
        WHERE rr.room_id = rm.room_id
          AND holds_room(r.status, r.hold_until)
          AND r.check_in_date  < CURRENT_DATE + 2    -- requested check-out
          AND r.check_out_date > CURRENT_DATE)       -- requested check-in
ORDER BY rm.room_no;
