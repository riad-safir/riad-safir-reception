-- CSC3326 Part 6 sample data. Run AFTER schema.sql on a dedicated database.
-- All guest, receipt and extra inventory records are synthetic educational examples.
-- OpenAI Codex assisted generation; FK, volume and rule checks accompany the package.
-- Synthetic expanded inventory is not a statement of the real property's capacity.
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


-- Synthetic expanded inventory for the assignment's minimum data volume.
-- These additional categories/rooms are demonstration records, not verified inventory.
INSERT INTO card_brand VALUES
 ('UnionPay'), ('JCB'), ('Discover'), ('Diners Club'), ('Maestro'), ('Visa Electron');
INSERT INTO bank VALUES
 ('Credit du Maroc'), ('BMCI'), ('CFG Bank'), ('Credit Agricole du Maroc');
INSERT INTO room_type (type_name, bed_config, max_occupancy, has_balcony, description) VALUES
 ('Patio Twin', '2 single beds', 2, false, 'Twin room by the courtyard'),
 ('Garden Double', '1 double bed', 2, false, 'Double room with garden outlook'),
 ('Terrace Double', '1 queen bed', 2, true, 'Double room opening onto a terrace'),
 ('Courtyard Triple', '1 double and 1 single bed', 3, false, 'Three-person courtyard room'),
 ('Family Room', '1 double and 2 single beds', 4, false, 'Family accommodation'),
 ('Junior Suite', '1 king bed and sofa bed', 3, false, 'Suite with a sitting area'),
 ('Terrace Suite', '1 king bed', 2, true, 'Suite with private outdoor seating'),
 ('Family Suite', '1 king and 2 single beds', 4, true, 'Large suite for four guests');
INSERT INTO room (room_type_id, room_no, room_name, floor_level)
SELECT t, (400 + t * 10 + n)::text,
       (ARRAY['Jasmin','Neroli','Argan','Rose','Santal','Ambre','Safran','Dattes'])[t-2]
         || ' ' || n::text,
       1 + ((t + n) % 3)
FROM generate_series(3, 10) t CROSS JOIN generate_series(1, 2) n
ORDER BY t, n;
INSERT INTO room_rate (room_type_id, rate_start_date, nightly_rate_mad)
SELECT t, d,
       (ARRAY[780,820,950,1050,1200,1350,1450,1650])[t-2] + uplift
FROM generate_series(3,10) t
CROSS JOIN (VALUES (DATE '2024-01-01', 0),
                   (business_today()-365, 40),
                   (business_today()-30, 90)) dates(d,uplift);

-- Fictional Moroccan guests; example.test addresses and synthetic document codes.
INSERT INTO guest (first_name,last_name,email,phone,nationality,id_doc_number) VALUES
 ('Youssef','Alaoui','youssef.alaoui@example.test','+212600000004','MA','DEMO-0004'),
 ('Salma','Berrada','salma.berrada@example.test','+212600000005','MA','DEMO-0005'),
 ('Omar','Tazi','omar.tazi@example.test','+212600000006','MA','DEMO-0006'),
 ('Imane','Fassi','imane.fassi@example.test','+212600000007','MA','DEMO-0007'),
 ('Mehdi','Lahlou','mehdi.lahlou@example.test','+212600000008','MA','DEMO-0008'),
 ('Nour','Amrani','nour.amrani@example.test','+212600000009','MA','DEMO-0009'),
 ('Hamza','Benjelloun','hamza.benjelloun@example.test','+212600000010','MA','DEMO-0010'),
 ('Aya','Chraibi','aya.chraibi@example.test','+212600000011','MA','DEMO-0011'),
 ('Anas','El Mansouri','anas.elmansouri@example.test','+212600000012','MA','DEMO-0012'),
 ('Kenza','Idrissi','kenza.idrissi@example.test','+212600000013','MA','DEMO-0013'),
 ('Ilyas','Benkirane','ilyas.benkirane@example.test','+212600000014','MA','DEMO-0014'),
 ('Hajar','Ziani','hajar.ziani@example.test','+212600000015','MA','DEMO-0015'),
 ('Ayoub','Ouazzani','ayoub.ouazzani@example.test','+212600000016','MA','DEMO-0016'),
 ('Meryem','El Fadili','meryem.elfadili@example.test','+212600000017','MA','DEMO-0017'),
 ('Reda','Lamrani','reda.lamrani@example.test','+212600000018','MA','DEMO-0018'),
 ('Chaimae','Bouzidi','chaimae.bouzidi@example.test','+212600000019','MA','DEMO-0019'),
 ('Bilal','Kettani','bilal.kettani@example.test','+212600000020','MA','DEMO-0020'),
 ('Dina','El Alami','dina.elalami@example.test','+212600000021','MA','DEMO-0021'),
 ('Zakaria','Sbai','zakaria.sbai@example.test','+212600000022','MA','DEMO-0022'),
 ('Sofia','Bennis','sofia.bennis@example.test','+212600000023','MA','DEMO-0023'),
 ('Adil','Mernissi','adil.mernissi@example.test','+212600000024','MA','DEMO-0024'),
 ('Ghita','Cherkaoui','ghita.cherkaoui@example.test','+212600000025','MA','DEMO-0025'),
 ('Rachid','Haddad','rachid.haddad@example.test','+212600000026','MA','DEMO-0026'),
 ('Lina','Rami','lina.rami@example.test','+212600000027','MA','DEMO-0027'),
 ('Karim','Mouline','karim.mouline@example.test','+212600000028','MA','DEMO-0028'),
 ('Asmaa','El Khattabi','asmaa.elkhattabi@example.test','+212600000029','MA','DEMO-0029'),
 ('Nabil','Azzouzi','nabil.azzouzi@example.test','+212600000030','MA','DEMO-0030'),
 ('Sanae','Tahiri','sanae.tahiri@example.test','+212600000031','MA','DEMO-0031'),
 ('Ismail','Jebli','ismail.jebli@example.test','+212600000032','MA','DEMO-0032'),
 ('Zineb','Lazrak','zineb.lazrak@example.test','+212600000033','MA','DEMO-0033'),
 ('Walid','Bousfiha','walid.bousfiha@example.test','+212600000034','MA','DEMO-0034'),
 ('Fatima','Slaoui','fatima.slaoui@example.test','+212600000035','MA','DEMO-0035'),
 ('Hicham','El Gharbi','hicham.elgharbi@example.test','+212600000036','MA','DEMO-0036'),
 ('Amina','Bennouna','amina.bennouna@example.test','+212600000037','MA','DEMO-0037'),
 ('Sami','Belhaj','sami.belhaj@example.test','+212600000038','MA','DEMO-0038'),
 ('Houda','Mekouar','houda.mekouar@example.test','+212600000039','MA','DEMO-0039'),
 ('Yassine','Ait Omar','yassine.aitomar@example.test','+212600000040','MA','DEMO-0040');

-- Thirty historical stays, each with card, transfer and cash receipts.
-- Global five-day spacing prevents accidental overlap even for multi-room stays.
DO $$
DECLARE
 i integer; booking integer; receipt integer; arrival date; departure date;
 total numeric; first_part numeric; second_part numeric; cash_part numeric;
 room_a integer; room_b integer; original_cash numeric; currency varchar;
BEGIN
 FOR i IN 1..30 LOOP
   arrival := business_today()-240+i*5;
   departure := arrival+2+(i%3);
   INSERT INTO reservation (guest_id,booking_date,check_in_date,check_out_date,channel,special_requests)
   VALUES (i+3,arrival-14,arrival,departure,
           CASE WHEN i%2=0 THEN 'Direct' ELSE 'Booking.com' END,
           CASE WHEN i%5=0 THEN 'Travelling from Rabat; quiet room requested' ELSE NULL END)
   RETURNING res_id INTO booking;
   room_a := 1+(i%21); room_b := 1+((i+7)%21);
   INSERT INTO room_reservation
   SELECT booking, r.room_id, LEAST(2,t.max_occupancy),rate_for_date(r.room_type_id,arrival-14)
   FROM room r JOIN room_type t USING(room_type_id) WHERE r.room_id=room_a;
   IF i%2=0 THEN
     INSERT INTO room_reservation
     SELECT booking, r.room_id, 1,rate_for_date(r.room_type_id,arrival-14)
     FROM room r WHERE r.room_id=room_b;
   END IF;
   SELECT charge_mad INTO total FROM reservation_financials WHERE res_id=booking;
   first_part := round(total*0.30,2); second_part := round(total*0.30,2);
   cash_part := total-first_part-second_part;
   INSERT INTO payment (res_id,payment_date,amount_mad,payment_method)
   VALUES (booking,arrival-13,first_part,'CARD') RETURNING payment_id INTO receipt;
   INSERT INTO card_payment VALUES
     (receipt,CASE WHEN i%2=0 THEN 'Visa' ELSE 'Mastercard' END,
      lpad((4000+i)::text,4,'0'),'AUTH-DEMO-'||lpad(i::text,3,'0'));
   INSERT INTO payment (res_id,payment_date,amount_mad,payment_method)
   VALUES (booking,arrival-7,second_part,'TRANSFER') RETURNING payment_id INTO receipt;
   INSERT INTO transfer_payment VALUES
     (receipt,CASE WHEN i%2=0 THEN 'CIH Bank' ELSE 'Attijariwafa Bank' END,
      'TRF-DEMO-'||lpad(i::text,4,'0'));
   currency := CASE WHEN i%4=0 THEN 'EUR' ELSE 'MAD' END;
   original_cash := CASE WHEN currency='EUR' THEN round(cash_part/10.6,2) ELSE cash_part END;
   INSERT INTO payment (res_id,payment_date,amount_mad,payment_method)
   VALUES (booking,arrival,cash_part,'CASH') RETURNING payment_id INTO receipt;
   INSERT INTO cash_payment VALUES
     (receipt,currency,original_cash,'CASH-DEMO-'||lpad(i::text,4,'0'));
   UPDATE reservation SET status='confirmed' WHERE res_id=booking;
   UPDATE reservation SET status='checked-in' WHERE res_id=booking;
   UPDATE reservation SET status='checked-out' WHERE res_id=booking;
 END LOOP;
 -- Five unpaid requests and five cancellations give non-payment and status cases.
 FOR i IN 31..40 LOOP
   arrival := business_today()+10+(i-31)*3;
   INSERT INTO reservation (guest_id,booking_date,check_in_date,check_out_date,channel)
   VALUES (4+(i%37),business_today(),arrival,arrival+2,'Direct') RETURNING res_id INTO booking;
   INSERT INTO room_reservation
   SELECT booking,room_id,1,rate_for_date(room_type_id,business_today())
   FROM room WHERE room_id=1+(i%21);
   IF i>35 THEN UPDATE reservation SET status='cancelled' WHERE res_id=booking; END IF;
 END LOOP;
END $$;
-- Force deferred business-rule checks before reporting a successful import.
SET CONSTRAINTS ALL IMMEDIATE;
COMMIT;

-- Required final statement: row count of EVERY business, lookup and internal table.
SELECT 'myriad.guest' AS table_name,count(*) AS row_count FROM myriad.guest
UNION ALL SELECT 'myriad.room_type',count(*) FROM myriad.room_type
UNION ALL SELECT 'myriad.room',count(*) FROM myriad.room
UNION ALL SELECT 'myriad.room_rate',count(*) FROM myriad.room_rate
UNION ALL SELECT 'myriad.reservation',count(*) FROM myriad.reservation
UNION ALL SELECT 'myriad.room_reservation',count(*) FROM myriad.room_reservation
UNION ALL SELECT 'myriad.payment',count(*) FROM myriad.payment
UNION ALL SELECT 'myriad.card_payment',count(*) FROM myriad.card_payment
UNION ALL SELECT 'myriad.cash_payment',count(*) FROM myriad.cash_payment
UNION ALL SELECT 'myriad.transfer_payment',count(*) FROM myriad.transfer_payment
UNION ALL SELECT 'myriad.card_brand',count(*) FROM myriad.card_brand
UNION ALL SELECT 'myriad.bank',count(*) FROM myriad.bank
UNION ALL SELECT 'myriad_internal.write_gate',count(*) FROM myriad_internal.write_gate
UNION ALL SELECT 'myriad_internal.agreed_room_rate',count(*) FROM myriad_internal.agreed_room_rate
ORDER BY table_name;
