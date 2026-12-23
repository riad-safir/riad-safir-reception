# every query the app runs lives here and the rules live in schema.sql

# home page room types with tonight's price
ROOM_TYPES = """
    SELECT t.room_type_id, t.type_name, t.bed_config, t.max_occupancy,
           t.has_balcony, t.description,
           rate_for_date(t.room_type_id, CURRENT_DATE) AS nightly_rate_mad
    FROM room_type t
    WHERE rate_for_date(t.room_type_id, CURRENT_DATE) IS NOT NULL
    ORDER BY nightly_rate_mad, t.type_name
"""

# Part 5 question 1 rooms free for every night of the stay
FREE_ROOMS = """
    SELECT rm.room_id, rm.room_no, rm.room_name, rt.room_type_id, rt.type_name, rt.bed_config,
           rt.has_balcony, rt.description, rt.max_occupancy,
           rate_for_date(rt.room_type_id, CURRENT_DATE) AS nightly_rate_mad
    FROM room rm
    JOIN room_type rt ON rt.room_type_id = rm.room_type_id
    WHERE rate_for_date(rt.room_type_id, CURRENT_DATE) IS NOT NULL
      AND NOT EXISTS (
            SELECT 1
            FROM room_reservation rr
            JOIN reservation r ON r.res_id = rr.res_id
            WHERE rr.room_id = rm.room_id
              AND holds_room(r.status, r.hold_until)
              AND r.check_in_date  < %(check_out)s
              AND r.check_out_date > %(check_in)s)
    ORDER BY nightly_rate_mad, rm.room_no
"""

ROOM_BY_ID = """
    SELECT rm.room_id, rm.room_no, rm.room_name, rt.type_name, rt.bed_config, rt.has_balcony,
           rt.description, rt.max_occupancy,
           rate_for_date(rt.room_type_id, CURRENT_DATE) AS nightly_rate_mad
    FROM room rm
    JOIN room_type rt ON rt.room_type_id = rm.room_type_id
    WHERE rm.room_id = %s AND rate_for_date(rt.room_type_id, CURRENT_DATE) IS NOT NULL
"""

# one booking and its money for the guest and desk pages
BOOKING = """
    SELECT r.*, g.first_name || ' ' || g.last_name AS guest_name,
           b.nights, b.charge_mad, b.paid_mad, b.deposit_mad, b.balance_due_mad, b.credit_mad,
           (r.status = 'pending' AND NOT holds_room(r.status, r.hold_until)) AS hold_expired
    FROM reservation r
    JOIN guest g               ON g.guest_id = r.guest_id
    JOIN reservation_balance b ON b.res_id = r.res_id
    WHERE r.res_id = %s
"""

BOOKING_ROOMS = """
    SELECT rm.room_no, rt.type_name, rr.num_guests, rr.agreed_rate_mad
    FROM room_reservation rr
    JOIN room rm      ON rm.room_id = rr.room_id
    JOIN room_type rt ON rt.room_type_id = rm.room_type_id
    WHERE rr.res_id = %s
    ORDER BY rm.room_no
"""

# each payment with its subtype row and nulls for the other two
BOOKING_PAYMENTS = """
    SELECT p.payment_id, p.payment_date, p.amount_mad, p.payment_method,
           c.card_brand, c.card_last4,
           h.currency_code, h.amount_in_currency, h.receipt_no,
           t.bank_name, t.transfer_ref
    FROM payment p
    LEFT JOIN card_payment c     ON c.payment_id = p.payment_id
    LEFT JOIN cash_payment h     ON h.payment_id = p.payment_id
    LEFT JOIN transfer_payment t ON t.payment_id = p.payment_id
    WHERE p.res_id = %s
    ORDER BY p.payment_date, p.payment_id
"""

FIND_BOOKING = """
    SELECT r.res_id
    FROM reservation r
    JOIN guest g ON g.guest_id = r.guest_id
    WHERE r.res_id = %s
      AND lower(g.email) = lower(%s)
      AND lower(g.last_name) = lower(%s)
"""

# Part 5 question 3 confirmed guests arriving today and their rooms
ARRIVALS_TODAY = """
    SELECT r.res_id, g.first_name || ' ' || g.last_name AS guest_name, g.phone,
           string_agg(rm.room_no, ', ' ORDER BY rm.room_no) AS room_nos,
           SUM(rr.num_guests) AS people,
           r.special_requests, b.balance_due_mad
    FROM reservation r
    JOIN guest g               ON g.guest_id = r.guest_id
    JOIN room_reservation rr   ON rr.res_id = r.res_id
    JOIN room rm               ON rm.room_id = rr.room_id
    JOIN reservation_balance b ON b.res_id = r.res_id
    WHERE r.status = 'confirmed' AND r.check_in_date = CURRENT_DATE
    GROUP BY r.res_id, g.first_name, g.last_name, g.phone, r.special_requests, b.balance_due_mad
    ORDER BY r.res_id
"""

# 'open' means the stays reception still has work on
BOOKINGS = """
    SELECT r.res_id, r.status, r.channel, r.check_in_date, r.check_out_date,
           g.first_name || ' ' || g.last_name AS guest_name,
           b.charge_mad, b.paid_mad, b.balance_due_mad,
           (r.status = 'pending' AND NOT holds_room(r.status, r.hold_until)) AS hold_expired
    FROM reservation r
    JOIN guest g               ON g.guest_id = r.guest_id
    JOIN reservation_balance b ON b.res_id = r.res_id
    WHERE %(status)s = 'all'
       OR (%(status)s = 'open' AND r.status IN ('pending', 'confirmed', 'checked-in'))
       OR r.status = %(status)s
    ORDER BY r.check_in_date DESC, r.res_id DESC
"""

GUESTS = "SELECT guest_id, first_name, last_name FROM guest ORDER BY last_name, first_name"

ROOMS = """
    SELECT rm.room_id, rm.room_no, rt.type_name, rt.max_occupancy
    FROM room rm
    JOIN room_type rt ON rt.room_type_id = rm.room_type_id
    ORDER BY rm.room_no
"""

# the hard query (Q4) per room type over a period
ROOM_TYPE_REPORT = """
    WITH sold AS (
        SELECT rm.room_type_id,
               SUM(LEAST(r.check_out_date, %(end)s::date)
                   - GREATEST(r.check_in_date, %(start)s::date)) AS nights_sold,
               SUM((LEAST(r.check_out_date, %(end)s::date)
                    - GREATEST(r.check_in_date, %(start)s::date)) * rr.agreed_rate_mad) AS revenue_mad
        FROM reservation r
        JOIN room_reservation rr ON rr.res_id = r.res_id
        JOIN room rm             ON rm.room_id = rr.room_id
        WHERE r.status = 'checked-out'
          AND r.check_in_date  < %(end)s
          AND r.check_out_date > %(start)s
        GROUP BY rm.room_type_id
    ),
    stock AS (
        SELECT room_type_id, COUNT(*) AS rooms FROM room GROUP BY room_type_id
    )
    SELECT t.type_name, stock.rooms,
           COALESCE(sold.nights_sold, 0) AS nights_sold,
           ROUND(100.0 * COALESCE(sold.nights_sold, 0)
                 / (stock.rooms * (%(end)s::date - %(start)s::date)), 1) AS occupancy_pct,
           COALESCE(sold.revenue_mad, 0) AS revenue_mad,
           ROUND(sold.revenue_mad / NULLIF(sold.nights_sold, 0), 2) AS avg_night_mad
    FROM room_type t
    JOIN stock     ON stock.room_type_id = t.room_type_id
    LEFT JOIN sold ON sold.room_type_id = t.room_type_id
    ORDER BY revenue_mad DESC
"""

GUEST_BY_DOC = "SELECT guest_id, first_name, last_name FROM guest WHERE id_doc_number = %s"

# a returning guest may have a new email or phone. empty values keep the old ones
UPDATE_GUEST_CONTACT = """
    UPDATE guest
    SET email = COALESCE(%s, email), phone = COALESCE(%s, phone),
        nationality = COALESCE(%s, nationality), city = COALESCE(%s, city)
    WHERE guest_id = %s
"""

ADD_GUEST = """
    INSERT INTO guest (first_name, last_name, email, phone, nationality, city, id_doc_number)
    VALUES (%s, %s, %s, %s, %s, %s, %s)
    RETURNING guest_id
"""

# starts as pending and holds its rooms for 15 minutes (Part 5 question F)
ADD_BOOKING = """
    INSERT INTO reservation (guest_id, check_in_date, check_out_date, channel, special_requests, hold_until)
    VALUES (%s, %s, %s, %s, %s, now() + INTERVAL '15 minutes')
    RETURNING res_id
"""

# no agreed_rate_mad here because the trigger fills it from the booking date
ADD_ROOM_LINE = "INSERT INTO room_reservation (res_id, room_id, num_guests) VALUES (%s, %s, %s)"

# a second desk waits here until the first one has saved its payment
LOCK_WRITES = "SELECT public.lock_booking_writes()"
LOCK_BOOKING = "SELECT 1 FROM reservation WHERE res_id = %s FOR UPDATE"

ADD_PAYMENT = """
    INSERT INTO payment (res_id, amount_mad, payment_method)
    VALUES (%s, %s, %s)
    RETURNING payment_id
"""
ADD_CARD = "INSERT INTO card_payment (payment_id, card_brand, card_last4, auth_code) VALUES (%s, %s, %s, %s)"
ADD_CASH = "INSERT INTO cash_payment (payment_id, currency_code, amount_in_currency, receipt_no) VALUES (%s, %s, %s, %s)"
ADD_TRANSFER = "INSERT INTO transfer_payment (payment_id, bank_name, transfer_ref) VALUES (%s, %s, %s)"

SET_STATUS = "UPDATE reservation SET status = %s WHERE res_id = %s"

CARD_RECEIPT_EXISTS = """
    SELECT 1 FROM payment p JOIN card_payment c USING (payment_id)
    WHERE p.res_id = %s AND c.card_brand = %s AND c.card_last4 = %s AND c.auth_code = %s
"""
