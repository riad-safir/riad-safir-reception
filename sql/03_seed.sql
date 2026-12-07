BEGIN;
SET LOCAL search_path TO myriad, pg_catalog;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM room_type) THEN
    RAISE EXCEPTION 'Seed refused: room_type already has rows. Use a fresh database.';
  END IF;
END
$$;

INSERT INTO card_brand (brand_name) VALUES
  ('Visa'),
  ('Mastercard'),
  ('CMI'),
  ('American Express');

INSERT INTO bank (bank_name) VALUES
  ('CIH Bank'),
  ('Attijariwafa Bank'),
  ('Banque Populaire'),
  ('Bank of Africa'),
  ('Societe Generale Maroc'),
  ('Al Barid Bank');

INSERT INTO room_type (type_name, bed_config, max_occupancy, has_balcony, description) VALUES
  ('Double Room', '1 double bed', 2, FALSE, 'Quiet courtyard room'),
  ('King Suite with Balcony', '1 king bed', 2, TRUE, 'Suite overlooking the riad terrace');

INSERT INTO room (room_type_id, room_no, room_name, floor_level) VALUES
  (1, '101', 'Patio', 1),
  (1, '102', 'Olive', 1),
  (1, '201', 'Cedar', 2),
  (1, '202', 'Zellige', 2),
  (2, '301', 'Atlas Suite', 3);

INSERT INTO room_rate (room_type_id, rate_start_date, nightly_rate_mad) VALUES
  (1, DATE '2024-01-01', 650.00),
  (1, business_today() - 30, 720.00),
  (2, DATE '2024-01-01', 1100.00),
  (2, business_today() - 30, 1250.00);

INSERT INTO guest (first_name, last_name, email, phone, nationality, id_doc_number) VALUES
  ('Amine', 'Bennani', 'amine.bennani@example.test', '+212600000001', 'MA', 'MA-****-1001'),
  ('Sara', 'El Idrissi', 'sara.elidrissi@example.test', '+212600000002', 'MA', 'MA-****-1002'),
  ('Lucas', 'Martin', 'lucas.martin@example.test', '+33600000003', 'FR', 'FR-****-1003');

INSERT INTO reservation (guest_id, booking_date, check_in_date, check_out_date, status, channel)
VALUES (
  1,
  business_today() - 10,
  business_today(),
  business_today() + 2,
  'pending',
  'Direct'
);

INSERT INTO room_reservation (res_id, room_id, num_guests, agreed_rate_mad) VALUES
  (1, 1, 2, rate_for_date(1, business_today() - 10)),
  (1, 2, 2, rate_for_date(1, business_today() - 10));

INSERT INTO payment (res_id, payment_date, amount_mad, payment_method)
VALUES (1, business_today() - 9, 900.00, 'CARD');

INSERT INTO card_payment (payment_id, card_brand, card_last4, auth_code)
VALUES (1, 'Visa', '4242', 'AUTH-DEMO-01');

UPDATE reservation SET status = 'confirmed' WHERE res_id = 1;

INSERT INTO reservation (
  guest_id, booking_date, check_in_date, check_out_date, status, channel, special_requests, hold_until
)
VALUES (
  2,
  business_today() - 2,
  business_today() + 1,
  business_today() + 4,
  'pending',
  'Booking.com',
  'Late arrival after 22:00',
  clock_timestamp() + make_interval(mins => pending_hold_minutes())
);

INSERT INTO room_reservation (res_id, room_id, num_guests, agreed_rate_mad) VALUES
  (2, 5, 2, rate_for_date(2, business_today() - 2));

INSERT INTO reservation (guest_id, booking_date, check_in_date, check_out_date, status, channel)
VALUES (
  3,
  business_today() - 8,
  business_today() - 5,
  business_today() - 2,
  'pending',
  'Direct'
);

INSERT INTO room_reservation (res_id, room_id, num_guests, agreed_rate_mad) VALUES
  (3, 3, 2, rate_for_date(1, business_today() - 8));

INSERT INTO payment (res_id, payment_date, amount_mad, payment_method)
SELECT 3, business_today() - 8, f.charge_mad - 500, 'TRANSFER'
FROM reservation_financials f WHERE f.res_id = 3;

INSERT INTO transfer_payment (payment_id, bank_name, transfer_ref)
VALUES (2, 'CIH Bank', 'TRF-DEMO-8841');

INSERT INTO payment (res_id, payment_date, amount_mad, payment_method)
VALUES (3, business_today() - 5, 500.00, 'CASH');

INSERT INTO cash_payment (payment_id, currency_code, amount_in_currency, receipt_no)
VALUES (3, 'EUR', 47.00, 'CASH-DEMO-03');

UPDATE reservation SET status = 'confirmed' WHERE res_id = 3;
UPDATE reservation SET status = 'checked-in' WHERE res_id = 3;
UPDATE reservation SET status = 'checked-out' WHERE res_id = 3;

SELECT 'room_type' AS entity, COUNT(*) AS n FROM room_type
UNION ALL SELECT 'room', COUNT(*) FROM room
UNION ALL SELECT 'guest', COUNT(*) FROM guest
UNION ALL SELECT 'reservation', COUNT(*) FROM reservation
UNION ALL SELECT 'payment', COUNT(*) FROM payment
ORDER BY 1;

COMMIT;
