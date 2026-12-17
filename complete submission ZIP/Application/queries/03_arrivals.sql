-- Which confirmed guests are expected to check in today, and in which rooms?
SET search_path TO myriad, pg_catalog;
SELECT r.res_id, g.first_name || ' ' || g.last_name AS lead_guest,
       string_agg(rm.room_no || ' (' || rt.type_name || ')',
                  ', ' ORDER BY rm.room_no) AS rooms
FROM reservation r JOIN guest g USING(guest_id)
JOIN room_reservation rr USING(res_id)
JOIN room rm USING(room_id) JOIN room_type rt USING(room_type_id)
WHERE r.status = 'confirmed' AND r.check_in_date = business_today()
GROUP BY r.res_id,g.first_name,g.last_name
ORDER BY r.res_id;
