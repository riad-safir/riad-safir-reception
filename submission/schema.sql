-- =====================================================================
-- MyRiad: reservation database for Riad Safir Marrakech
-- CSC 3326 Project Part 6 (PostgreSQL 14 or later)
-- Soulaymane Alahiane 158002, Jihad El Hajji Anouar 158753,
-- Hafsa El Mahfoudy 158085
--
-- Run the whole file in pgAdmin (Query Tool, F5) or: psql -f schema.sql
-- Then run data.sql. Running this file again resets everything.
-- =====================================================================

-- Start from an empty schema, as atlas.sql does.
DROP SCHEMA IF EXISTS public CASCADE;
CREATE SCHEMA public;
GRANT ALL ON SCHEMA public TO PUBLIC;
SET search_path TO public;

-- Every surrogate key is GENERATED ALWAYS AS IDENTITY, so a key should never
-- change. Every foreign key says ON UPDATE RESTRICT, so a forced key change on
-- a row that is still referenced is refused. The ON DELETE action is chosen
-- one by one below.
--
-- Money columns are NUMERIC. PostgreSQL accepts 'NaN' in NUMERIC and treats it
-- as larger than any number, so "amount > 0" alone would let NaN through.
-- Every money CHECK below also says <> 'NaN'.


-- ---------- 1. Tables with no foreign keys ----------

-- R1: the lead guest. Names are required. Contact, city and ID details are
-- optional because a booking can come in before we know them. The city and
-- the ID number go on the police guest form at check-in.
CREATE TABLE guest (
    guest_id       INTEGER      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    first_name     VARCHAR(80)  NOT NULL CHECK (btrim(first_name) <> ''),
    last_name      VARCHAR(80)  NOT NULL CHECK (btrim(last_name) <> ''),
    email          VARCHAR(254) CHECK (email ~ '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+[.][A-Za-z]{2,}$'),
    phone          VARCHAR(16)  CHECK (phone ~ '^[+][1-9][0-9]{6,14}$'),   -- +212612345678
    nationality    VARCHAR(40),
    city           VARCHAR(60),                                          -- home city
    -- CIN or passport. Optional unique attribute: a supplied number identifies one person
    id_doc_number  VARCHAR(20)  UNIQUE CHECK (id_doc_number ~ '^[A-Z0-9]{5,20}$')
);

-- R3, R9: a room category and how many people it sleeps.
CREATE TABLE room_type (
    room_type_id   INTEGER      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    type_name      VARCHAR(60)  NOT NULL UNIQUE,
    bed_config     VARCHAR(60)  NOT NULL,
    max_occupancy  SMALLINT     NOT NULL CHECK (max_occupancy > 0),        -- R9
    has_balcony    BOOLEAN      NOT NULL DEFAULT FALSE,
    description    TEXT,
    -- R9: a Double Room sleeps exactly two, however the name is typed
    CONSTRAINT double_room_sleeps_two
        CHECK (regexp_replace(lower(btrim(type_name)), '\s+', ' ', 'g') <> 'double room'
               OR max_occupancy = 2)
);


-- ---------- 2. Tables that reference them ----------

-- R3: each physical room has exactly one type.
CREATE TABLE room (
    room_id        INTEGER      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    room_no        VARCHAR(10)  NOT NULL UNIQUE,                 -- printed on the door
    room_name      VARCHAR(40),
    floor_level    SMALLINT     CHECK (floor_level >= 0),        -- 0 is the patio level
    room_type_id   INTEGER      NOT NULL
        -- RESTRICT: a type that still has rooms cannot disappear
        REFERENCES room_type (room_type_id) ON DELETE RESTRICT ON UPDATE RESTRICT
);

-- R6: price history. One nightly rate per type and start date. A rate stays in
-- force until the next start date for the same type.
CREATE TABLE room_rate (
    room_type_id     INTEGER       NOT NULL
        -- CASCADE: a rate is a weak entity, it means nothing without its type
        REFERENCES room_type (room_type_id) ON DELETE CASCADE ON UPDATE RESTRICT,
    rate_start_date  DATE          NOT NULL,
    nightly_rate_mad NUMERIC(8,2)  NOT NULL
        CHECK (nightly_rate_mad > 0 AND nightly_rate_mad <> 'NaN'),            -- R6
    PRIMARY KEY (room_type_id, rate_start_date)
);

-- R1, R4, R10: one booking made by one lead guest. All its rooms share the dates.
CREATE TABLE reservation (
    res_id            INTEGER      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    guest_id          INTEGER      NOT NULL                                  -- R1
        -- RESTRICT: we keep a guest while any of their bookings exists
        REFERENCES guest (guest_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    booking_date      DATE         NOT NULL DEFAULT CURRENT_DATE,
    check_in_date     DATE         NOT NULL,                                 -- R4
    check_out_date    DATE         NOT NULL,                                 -- R4
    status            VARCHAR(11)  NOT NULL DEFAULT 'pending'                -- R10
        CHECK (status IN ('pending', 'confirmed', 'checked-in', 'checked-out', 'cancelled')),
    channel           VARCHAR(12)  NOT NULL
        CHECK (channel IN ('Website', 'Booking.com', 'Phone', 'Email', 'Walk-in')),
    special_requests  TEXT,
    -- Part 5 question F: a pending request holds its rooms until this time
    hold_until        TIMESTAMPTZ,
    -- R4: check-out is at least one night after check-in
    CONSTRAINT reservation_stay_dates CHECK (check_out_date > check_in_date),
    -- R4: nobody books a stay that already started
    CONSTRAINT booked_before_arrival  CHECK (booking_date <= check_in_date),
    -- backup for the trigger below, which clears the hold when a booking leaves pending
    CONSTRAINT only_pending_holds     CHECK (hold_until IS NULL OR status = 'pending')
);

-- R2: the bridge between RESERVATION and ROOM. R6: it keeps the agreed price.
CREATE TABLE room_reservation (
    res_id           INTEGER       NOT NULL
        -- CASCADE: a room line is part of its booking and goes with it
        REFERENCES reservation (res_id) ON DELETE CASCADE ON UPDATE RESTRICT,
    room_id          INTEGER       NOT NULL
        -- RESTRICT: a room that was ever booked stays, so history stays correct
        REFERENCES room (room_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    num_guests       SMALLINT      NOT NULL CHECK (num_guests > 0),          -- R9
    agreed_rate_mad  NUMERIC(8,2)  NOT NULL
        CHECK (agreed_rate_mad > 0 AND agreed_rate_mad <> 'NaN'),              -- R6
    -- R2: the same room appears at most once in a booking
    PRIMARY KEY (res_id, room_id)
);

-- R7: money received for one booking, always recorded in MAD.
CREATE TABLE payment (
    payment_id      INTEGER        GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    res_id          INTEGER        NOT NULL                                  -- R7
        -- RESTRICT: money received must never vanish with a booking.
        -- payment_rules below also stops a payment being edited or deleted
        REFERENCES reservation (res_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    payment_date    DATE           NOT NULL DEFAULT CURRENT_DATE,
    amount_mad      NUMERIC(10,2)  NOT NULL
        CHECK (amount_mad > 0 AND amount_mad <> 'NaN'),                        -- R7
    -- R8: the subtype discriminator
    payment_method  VARCHAR(8)     NOT NULL
        CHECK (payment_method IN ('CARD', 'CASH', 'TRANSFER'))
);


-- ---------- 3. The payment subtypes (R8) ----------
-- Each subtype takes payment_id as PK and FK. Being the PK, that 1:1 foreign
-- key is UNIQUE, so a payment has zero or one row in each subtype table.

-- R8a
CREATE TABLE card_payment (
    payment_id  INTEGER     PRIMARY KEY
        -- CASCADE: the card details are part of the payment and go with it
        REFERENCES payment (payment_id) ON DELETE CASCADE ON UPDATE RESTRICT,
    card_brand  VARCHAR(16) NOT NULL
        CHECK (card_brand IN ('Visa', 'Mastercard', 'CMI', 'American Express')),
    card_last4  CHAR(4)     NOT NULL CHECK (card_last4 ~ '^[0-9]{4}$'),
    auth_code   VARCHAR(12) NOT NULL CHECK (auth_code ~ '^[A-Z0-9]{6,12}$')
);

-- R8b: cash can be MAD or EUR. amount_in_currency is what the guest handed over.
CREATE TABLE cash_payment (
    payment_id          INTEGER       PRIMARY KEY
        -- CASCADE: same reason as card_payment
        REFERENCES payment (payment_id) ON DELETE CASCADE ON UPDATE RESTRICT,
    currency_code       CHAR(3)       NOT NULL DEFAULT 'MAD'
        CHECK (currency_code IN ('MAD', 'EUR')),
    amount_in_currency  NUMERIC(10,2) NOT NULL
        CHECK (amount_in_currency > 0 AND amount_in_currency <> 'NaN'),
    receipt_no          VARCHAR(12)   NOT NULL UNIQUE      -- one receipt book, no repeats
        CHECK (btrim(receipt_no) <> '')
);

-- R8c
CREATE TABLE transfer_payment (
    payment_id    INTEGER     PRIMARY KEY
        -- CASCADE: same reason as card_payment
        REFERENCES payment (payment_id) ON DELETE CASCADE ON UPDATE RESTRICT,
    bank_name     VARCHAR(40) NOT NULL CHECK (btrim(bank_name) <> ''),
    transfer_ref  VARCHAR(30) NOT NULL CHECK (btrim(transfer_ref) <> ''),
    -- a bank never reuses a reference
    UNIQUE (bank_name, transfer_ref)
);


-- ---------- 4. Helpers used by the rules and the queries ----------

-- R6: the catalogue rate of a room type on a given day
CREATE FUNCTION rate_for_date(p_type INTEGER, p_day DATE)
RETURNS NUMERIC LANGUAGE sql STABLE AS $$
    SELECT nightly_rate_mad
    FROM room_rate
    WHERE room_type_id = p_type AND rate_start_date <= p_day
    ORDER BY rate_start_date DESC
    LIMIT 1;
$$;

-- R5: does a booking block its rooms? Every booking that is going ahead or
-- already happened does. A pending one only while its 15 minute hold runs.
-- Cancelled bookings never do.
CREATE FUNCTION holds_room(p_status VARCHAR, p_hold_until TIMESTAMPTZ)
RETURNS BOOLEAN LANGUAGE sql STABLE AS $$
    SELECT p_status IN ('confirmed', 'checked-in', 'checked-out')
        OR (p_status = 'pending' AND p_hold_until > now());
$$;

-- Money per booking. Totals are computed here, never stored (see report B3).
-- Room charges and payments are summed separately, then joined, so a booking
-- with two rooms and three payments is not counted six times.
CREATE VIEW reservation_balance AS
SELECT res_id, nights, charge_mad, paid_mad,
       ROUND(CEIL(charge_mad * 30) / 100, 2) AS deposit_mad,     -- R10: 30%, rounded up
       GREATEST(charge_mad - paid_mad, 0)   AS balance_due_mad,
       GREATEST(paid_mad - charge_mad, 0)   AS credit_mad
FROM (
    SELECT r.res_id,
           r.check_out_date - r.check_in_date                              AS nights,
           (r.check_out_date - r.check_in_date) * COALESCE(rooms.per_night, 0) AS charge_mad,
           COALESCE(paid.total, 0)                                          AS paid_mad
    FROM reservation r
    LEFT JOIN (SELECT res_id, SUM(agreed_rate_mad) AS per_night
               FROM room_reservation GROUP BY res_id) rooms ON rooms.res_id = r.res_id
    LEFT JOIN (SELECT res_id, SUM(amount_mad) AS total
               FROM payment GROUP BY res_id) paid ON paid.res_id = r.res_id
) totals;


-- ---------- 5. Rules a CHECK cannot express (triggers) ----------

-- R10 and the 15 minute hold. Runs before each change to a reservation.
CREATE FUNCTION reservation_rules() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.status IN ('checked-in', 'checked-out') THEN
            RAISE EXCEPTION 'Booking % has started, so it stays in the records.', OLD.res_id;
        END IF;
        RETURN OLD;
    END IF;

    IF NEW.status NOT IN ('pending', 'confirmed', 'checked-in', 'checked-out', 'cancelled') THEN
        RAISE EXCEPTION 'Unknown status %.', NEW.status;
    END IF;

    -- R10: a guest is checked in and out by the desk, one step at a time,
    -- so a new booking can only start as pending, confirmed or cancelled
    IF TG_OP = 'INSERT' AND NEW.status IN ('checked-in', 'checked-out') THEN
        RAISE EXCEPTION 'A new booking cannot start as %. Confirm it, then check the guest in.', NEW.status;
    END IF;

    IF TG_OP = 'UPDATE' THEN
        -- R6: the agreed price was taken on the booking date
        IF NEW.booking_date <> OLD.booking_date THEN
            RAISE EXCEPTION 'The booking date fixes the agreed price, so it cannot change.';
        END IF;
        -- R10: the only allowed status moves
        IF NEW.status <> OLD.status AND NOT (
               (OLD.status = 'pending'    AND NEW.status IN ('confirmed', 'cancelled'))
            OR (OLD.status = 'confirmed'  AND NEW.status IN ('checked-in', 'cancelled'))
            OR (OLD.status = 'checked-in' AND NEW.status = 'checked-out')) THEN
            RAISE EXCEPTION 'A booking cannot go from % to %.', OLD.status, NEW.status;
        END IF;
        -- R10: the status has to agree with the calendar
        IF NEW.status <> OLD.status AND NEW.status = 'confirmed' AND NEW.check_in_date < CURRENT_DATE THEN
            RAISE EXCEPTION 'Booking % was due on %, which has passed, so it cannot be confirmed.',
                NEW.res_id, NEW.check_in_date;
        END IF;
        IF NEW.status <> OLD.status AND NEW.status = 'checked-in' AND NEW.check_in_date > CURRENT_DATE THEN
            RAISE EXCEPTION 'Booking % arrives on %. Check-in opens that day.', NEW.res_id, NEW.check_in_date;
        END IF;
        IF OLD.status IN ('checked-in', 'checked-out')
           AND (NEW.check_in_date <> OLD.check_in_date OR NEW.check_out_date <> OLD.check_out_date) THEN
            RAISE EXCEPTION 'The dates of a stay that has started cannot change.';
        END IF;
        IF NEW.hold_until IS DISTINCT FROM OLD.hold_until AND NEW.hold_until IS NOT NULL THEN
            RAISE EXCEPTION 'A hold cannot be restarted or made longer.';
        END IF;
    END IF;

    IF NEW.hold_until > now() + INTERVAL '15 minutes' THEN
        RAISE EXCEPTION 'A pending booking holds its rooms for 15 minutes at most.';
    END IF;
    -- once a booking leaves pending, the hold has no meaning
    IF NEW.status <> 'pending' THEN
        NEW.hold_until := NULL;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER reservation_rules
    BEFORE INSERT OR UPDATE OR DELETE ON reservation
    FOR EACH ROW EXECUTE FUNCTION reservation_rules();

-- R6 and R9 on each room line. Runs before the row is written.
CREATE FUNCTION room_line_rules() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    v_type      INTEGER;
    v_max       SMALLINT;
    v_room_no   VARCHAR;
    v_booked_on DATE;
    v_rate      NUMERIC;
BEGIN
    -- once the guest is in, the rooms of the stay are history
    IF EXISTS (SELECT 1 FROM reservation
               WHERE res_id = CASE WHEN TG_OP = 'DELETE' THEN OLD.res_id ELSE NEW.res_id END
                 AND status IN ('checked-in', 'checked-out')) THEN
        RAISE EXCEPTION 'The rooms of a stay cannot change once the guest has checked in.';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    IF TG_OP = 'UPDATE'
       AND (NEW.res_id, NEW.room_id, NEW.agreed_rate_mad) <> (OLD.res_id, OLD.room_id, OLD.agreed_rate_mad) THEN
        RAISE EXCEPTION 'Only the guest count of a room line can change. Remove the line and add a new one.';
    END IF;

    SELECT t.room_type_id, t.max_occupancy, r.room_no
      INTO v_type, v_max, v_room_no
    FROM room r JOIN room_type t ON t.room_type_id = r.room_type_id
    WHERE r.room_id = NEW.room_id;
    IF NOT FOUND THEN
        RETURN NEW;   -- the foreign key will report the missing room
    END IF;

    -- R9: guest count from 1 to the room type maximum
    IF NEW.num_guests > v_max THEN
        RAISE EXCEPTION 'Room % sleeps at most % guests.', v_room_no, v_max;
    END IF;

    -- R6: the agreed price is the rate in force on the booking date.
    -- If the row leaves it empty, we fill it in.
    IF TG_OP = 'INSERT' THEN
        SELECT booking_date INTO v_booked_on FROM reservation WHERE res_id = NEW.res_id;
        v_rate := rate_for_date(v_type, v_booked_on);
        IF v_rate IS NULL AND v_booked_on IS NOT NULL THEN
            RAISE EXCEPTION 'No rate covers room % on %.', v_room_no, v_booked_on;
        END IF;
        IF NEW.agreed_rate_mad IS NULL THEN
            NEW.agreed_rate_mad := v_rate;
        ELSIF NEW.agreed_rate_mad <> v_rate THEN
            RAISE EXCEPTION 'Room % was % MAD a night on the booking date.', v_room_no, v_rate;
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER room_line_rules
    BEFORE INSERT OR UPDATE OR DELETE ON room_reservation
    FOR EACH ROW EXECUTE FUNCTION room_line_rules();


-- The next three checks look at several rows or tables at once, so they run
-- as DEFERRABLE INITIALLY DEFERRED constraint triggers: PostgreSQL waits until
-- COMMIT. That lets one transaction insert a booking, its rooms and its
-- payments in any order before the rules are tested.

-- R2, R5 and R10 for one booking
CREATE FUNCTION check_booking(p_res_id INTEGER) RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    b        reservation%ROWTYPE;
    bal      reservation_balance%ROWTYPE;
    v_clash  VARCHAR;
BEGIN
    SELECT * INTO b FROM reservation WHERE res_id = p_res_id;
    IF NOT FOUND THEN
        RETURN;   -- the booking was deleted, nothing to check
    END IF;

    -- R2: at least one room
    IF NOT EXISTS (SELECT 1 FROM room_reservation WHERE res_id = p_res_id) THEN
        RAISE EXCEPTION 'A booking needs at least one room.';
    END IF;

    -- R5: no room is held twice on the same night. Nights run from check-in
    -- up to but not including check-out, so same day turnover is fine.
    IF holds_room(b.status, b.hold_until) THEN
        -- two desks booking at the same second would each miss the other's
        -- row, so this lock makes the room checks run one at a time
        PERFORM pg_advisory_xact_lock(3326);
        SELECT rm.room_no INTO v_clash
        FROM room_reservation mine
        JOIN room_reservation other ON other.room_id = mine.room_id
                                   AND other.res_id <> mine.res_id
        JOIN reservation o          ON o.res_id = other.res_id
        JOIN room rm                ON rm.room_id = mine.room_id
        WHERE mine.res_id = p_res_id
          AND holds_room(o.status, o.hold_until)
          AND o.check_in_date  < b.check_out_date
          AND o.check_out_date > b.check_in_date
        LIMIT 1;
        IF FOUND THEN
            RAISE EXCEPTION 'Room % is already taken for some of these nights.', v_clash;
        END IF;
    END IF;

    -- R10: 30% deposit to confirm, everything paid by check-in
    SELECT * INTO bal FROM reservation_balance WHERE res_id = p_res_id;
    IF b.status = 'confirmed'
       AND bal.paid_mad < bal.deposit_mad THEN
        RAISE EXCEPTION 'Booking % needs a deposit of % MAD to be confirmed. Paid so far: % MAD.',
            p_res_id, bal.deposit_mad, bal.paid_mad;
    END IF;
    IF b.status IN ('checked-in', 'checked-out') AND bal.balance_due_mad > 0 THEN
        RAISE EXCEPTION 'Booking % still owes % MAD. Everything is paid by check-in.',
            p_res_id, bal.balance_due_mad;
    END IF;
END;
$$;

CREATE FUNCTION booking_changed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP IN ('UPDATE', 'DELETE') THEN PERFORM check_booking(OLD.res_id); END IF;
    IF TG_OP IN ('INSERT', 'UPDATE') THEN PERFORM check_booking(NEW.res_id); END IF;
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER booking_check AFTER INSERT OR UPDATE ON reservation
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION booking_changed();
CREATE CONSTRAINT TRIGGER booking_check AFTER INSERT OR UPDATE OR DELETE ON room_reservation
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION booking_changed();
CREATE CONSTRAINT TRIGGER booking_check AFTER INSERT OR UPDATE OR DELETE ON payment
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION booking_changed();

-- R8: exactly one subtype row, and it matches payment_method (disjoint and total)
CREATE FUNCTION check_payment(p_payment_id INTEGER) RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    p        payment%ROWTYPE;
    v_count  INTEGER;
    v_kind   VARCHAR;
BEGIN
    SELECT * INTO p FROM payment WHERE payment_id = p_payment_id;
    IF NOT FOUND THEN
        RETURN;   -- the payment was deleted and its subtype row went with it
    END IF;

    SELECT COUNT(*), MIN(kind) INTO v_count, v_kind
    FROM (SELECT 'CARD' AS kind FROM card_payment WHERE payment_id = p_payment_id
          UNION ALL
          SELECT 'CASH' FROM cash_payment WHERE payment_id = p_payment_id
          UNION ALL
          SELECT 'TRANSFER' FROM transfer_payment WHERE payment_id = p_payment_id) kinds;

    IF v_count <> 1 OR v_kind <> p.payment_method THEN
        RAISE EXCEPTION 'Payment % is %, so it needs one % row and no other kind.',
            p_payment_id, p.payment_method, lower(p.payment_method);
    END IF;

    -- R7: money is recorded on a real day, after the booking existed
    IF p.payment_date > CURRENT_DATE THEN
        RAISE EXCEPTION 'Payment % is dated %, which is in the future.', p_payment_id, p.payment_date;
    END IF;
    IF p.payment_date < (SELECT booking_date FROM reservation WHERE res_id = p.res_id) THEN
        RAISE EXCEPTION 'Payment % is dated before its booking was made.', p_payment_id;
    END IF;

    -- R8b: for cash in dirhams, the amount handed over is the amount booked
    IF EXISTS (SELECT 1 FROM cash_payment
               WHERE payment_id = p_payment_id
                 AND currency_code = 'MAD'
                 AND amount_in_currency <> p.amount_mad) THEN
        RAISE EXCEPTION 'Payment % is MAD cash, so both amounts must be equal.', p_payment_id;
    END IF;
END;
$$;

CREATE FUNCTION payment_changed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP IN ('UPDATE', 'DELETE') THEN PERFORM check_payment(OLD.payment_id); END IF;
    IF TG_OP IN ('INSERT', 'UPDATE') THEN PERFORM check_payment(NEW.payment_id); END IF;
    RETURN NULL;
END;
$$;

-- R7: a payment is a record of money received. A mistake is fixed with a
-- new payment, never by editing or deleting the old one
CREATE FUNCTION payment_rules() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Payment % is a record of money received, so it cannot be changed or deleted.',
        OLD.payment_id;
END;
$$;

CREATE TRIGGER payment_rules
    BEFORE UPDATE OR DELETE ON payment
    FOR EACH ROW EXECUTE FUNCTION payment_rules();

-- the card, cash and transfer details are part of the same record
CREATE TRIGGER payment_rules
    BEFORE UPDATE OR DELETE ON card_payment
    FOR EACH ROW EXECUTE FUNCTION payment_rules();
CREATE TRIGGER payment_rules
    BEFORE UPDATE OR DELETE ON cash_payment
    FOR EACH ROW EXECUTE FUNCTION payment_rules();
CREATE TRIGGER payment_rules
    BEFORE UPDATE OR DELETE ON transfer_payment
    FOR EACH ROW EXECUTE FUNCTION payment_rules();

CREATE CONSTRAINT TRIGGER payment_check AFTER INSERT OR UPDATE ON payment
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION payment_changed();
CREATE CONSTRAINT TRIGGER payment_check AFTER INSERT OR UPDATE OR DELETE ON card_payment
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION payment_changed();
CREATE CONSTRAINT TRIGGER payment_check AFTER INSERT OR UPDATE OR DELETE ON cash_payment
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION payment_changed();
CREATE CONSTRAINT TRIGGER payment_check AFTER INSERT OR UPDATE OR DELETE ON transfer_payment
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION payment_changed();

-- R3, R6, R9 for one room type: at least one room, at least one rate, and no
-- existing room line above its capacity
CREATE FUNCTION check_room_type(p_type INTEGER) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM room_type WHERE room_type_id = p_type) THEN
        RETURN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM room WHERE room_type_id = p_type) THEN
        RAISE EXCEPTION 'Room type % needs at least one room.', p_type;            -- R3
    END IF;
    IF NOT EXISTS (SELECT 1 FROM room_rate WHERE room_type_id = p_type) THEN
        RAISE EXCEPTION 'Room type % needs at least one rate.', p_type;            -- R6
    END IF;
    IF EXISTS (
        SELECT 1 FROM room_reservation rr
        JOIN room rm USING (room_id)
        JOIN reservation b USING (res_id)
        WHERE rm.room_type_id = p_type
          AND rate_for_date(p_type, b.booking_date) IS NULL
    ) THEN
        RAISE EXCEPTION 'Room type % needs a rate covering each booking date.', p_type;
    END IF;
    IF EXISTS (SELECT 1
               FROM room_reservation rr
               JOIN room r      ON r.room_id = rr.room_id
               JOIN room_type t ON t.room_type_id = r.room_type_id
               WHERE t.room_type_id = p_type AND rr.num_guests > t.max_occupancy) THEN
        RAISE EXCEPTION 'Room type % would have a booking above its capacity.', p_type;  -- R9
    END IF;
END;
$$;

CREATE FUNCTION room_type_changed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP IN ('UPDATE', 'DELETE') THEN PERFORM check_room_type(OLD.room_type_id); END IF;
    IF TG_OP IN ('INSERT', 'UPDATE') THEN PERFORM check_room_type(NEW.room_type_id); END IF;
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER room_type_check AFTER INSERT OR UPDATE ON room_type
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION room_type_changed();
CREATE CONSTRAINT TRIGGER room_type_check AFTER UPDATE OR DELETE ON room
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION room_type_changed();
CREATE CONSTRAINT TRIGGER room_type_check AFTER UPDATE OR DELETE ON room_rate
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION room_type_changed();


-- ---------- 6. Indexes for the foreign keys we search on ----------
CREATE INDEX room_by_type        ON room (room_type_id);
CREATE INDEX booking_by_guest    ON reservation (guest_id);
CREATE INDEX booking_by_arrival  ON reservation (check_in_date);
CREATE INDEX line_by_room        ON room_reservation (room_id);
CREATE INDEX payment_by_booking  ON payment (res_id);

-- Serialize related writes before any row is changed. Updating a real row
-- also forces stale repeatable-read writers to retry (the Part 6 PR #7 gate).
CREATE SCHEMA IF NOT EXISTS myriad_internal;
CREATE TABLE IF NOT EXISTS myriad_internal.write_gate (
    singleton boolean PRIMARY KEY CHECK (singleton)
);
INSERT INTO myriad_internal.write_gate VALUES (true) ON CONFLICT DO NOTHING;

CREATE FUNCTION lock_booking_writes() RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog AS $$
    UPDATE myriad_internal.write_gate SET singleton = true WHERE singleton;
$$;

CREATE FUNCTION gate_booking_statement() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    IF TG_OP = 'TRUNCATE' THEN
        RAISE EXCEPTION 'Use DELETE so related records can be checked.';
    END IF;
    PERFORM public.lock_booking_writes();
    RETURN NULL;
END;
$$;

DO $$
DECLARE
    relation name;
BEGIN
    FOREACH relation IN ARRAY ARRAY['guest', 'reservation', 'room_reservation',
        'room_type', 'room', 'room_rate', 'payment', 'card_payment',
        'cash_payment', 'transfer_payment']
    LOOP
        EXECUTE format('CREATE TRIGGER gate_writes BEFORE INSERT OR UPDATE OR DELETE OR TRUNCATE
                        ON public.%I FOR EACH STATEMENT EXECUTE FUNCTION public.gate_booking_statement()', relation);
    END LOOP;
END;
$$;
