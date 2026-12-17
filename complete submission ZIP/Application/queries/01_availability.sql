-- Which physical Double Rooms are free for every night of the requested stay?
SET search_path TO myriad, pg_catalog;
SELECT rm.room_no, rt.type_name, rt.max_occupancy
FROM room rm JOIN room_type rt USING (room_type_id)
WHERE rt.type_name = 'Double Room'
  AND NOT EXISTS (
    SELECT 1 FROM room_reservation rr
    JOIN reservation r USING (res_id)
    WHERE rr.room_id = rm.room_id
      AND reservation_holds_room(r.status, r.hold_until)
      AND r.check_in_date < business_today() + 2
      AND r.check_out_date > business_today()
  )
ORDER BY rm.room_no;
