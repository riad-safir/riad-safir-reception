-- MyRiad / Riad Safir Marrakech
-- CSC 3326 — PostgreSQL schema (draft 1)
--
-- Design follows the team Part 5 Extended ERD:
--   GUEST, ROOM_TYPE, ROOM, ROOM_RATE, RESERVATION,
--   ROOM_RESERVATION, PAYMENT + CARD / CASH / TRANSFER subtypes.
--
-- This file is tables, keys, checks, and indexes only.
-- Views and helper functions live in 02_views.sql.
-- Sample rows live in 03_seed.sql.
--
-- Install into an empty database:
--   psql -X -v ON_ERROR_STOP=1 -d myriad -f sql/01_schema.sql
--   psql -X -v ON_ERROR_STOP=1 -d myriad -f sql/02_views.sql
--   psql -X -v ON_ERROR_STOP=1 -d myriad -f sql/03_seed.sql

BEGIN;

CREATE SCHEMA IF NOT EXISTS myriad;
SET LOCAL search_path TO myriad, pg_catalog;

-- Business calendar for the riad (Casablanca), not the OS timezone of the laptop.
CREATE OR REPLACE FUNCTION business_today()
RETURNS date
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
  SELECT (CURRENT_TIMESTAMP AT TIME ZONE 'Africa/Casablanca')::date;
$$;

-- ---------------------------------------------------------------------------
-- Core catalogue
-- ---------------------------------------------------------------------------

CREATE TABLE guest (
    guest_id      integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    first_name    varchar(80)  NOT NULL CHECK (btrim(first_name) <> ''),
    last_name     varchar(80)  NOT NULL CHECK (btrim(last_name) <> ''),
    email         varchar(254),
    phone         varchar(40),
    nationality   varchar(80),
    id_doc_number varchar(40)
);

CREATE TABLE room_type (
    room_type_id  integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    type_name     varchar(80)  NOT NULL UNIQUE CHECK (btrim(type_name) <> ''),
    bed_config    varchar(100) NOT NULL CHECK (btrim(bed_config) <> ''),
    max_occupancy smallint     NOT NULL CHECK (max_occupancy > 0),
    has_balcony   boolean      NOT NULL DEFAULT FALSE,
    description   text,
    -- Rule 9: Double Room max occupancy is 2.
    CONSTRAINT double_room_capacity
      CHECK (lower(btrim(type_name)) <> 'double room' OR max_occupancy = 2)
);

CREATE TABLE room (
    room_id      integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    room_type_id integer NOT NULL
                 REFERENCES room_type (room_type_id)
                 ON UPDATE RESTRICT ON DELETE RESTRICT,
    room_no      varchar(12) NOT NULL UNIQUE CHECK (btrim(room_no) <> ''),
    room_name    varchar(80),
    floor_level  smallint
);

-- History of catalogue prices (Rule 6). Composite key keeps past rates.
CREATE TABLE room_rate (
    room_type_id     integer NOT NULL
                     REFERENCES room_type (room_type_id)
                     ON UPDATE RESTRICT ON DELETE RESTRICT,
    rate_start_date  date NOT NULL CHECK (isfinite(rate_start_date)),
    nightly_rate_mad numeric(10, 2) NOT NULL
                     CHECK (nightly_rate_mad > 0),
    PRIMARY KEY (room_type_id, rate_start_date)
);

-- ---------------------------------------------------------------------------
-- Bookings
-- ---------------------------------------------------------------------------

CREATE TABLE reservation (
    res_id           integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    guest_id         integer NOT NULL
                     REFERENCES guest (guest_id)
                     ON UPDATE RESTRICT ON DELETE RESTRICT,
    booking_date     date NOT NULL DEFAULT business_today()
                     CHECK (isfinite(booking_date)),
    check_in_date    date NOT NULL CHECK (isfinite(check_in_date)),
    check_out_date   date NOT NULL CHECK (isfinite(check_out_date)),
    status           varchar(12) NOT NULL DEFAULT 'pending'
                     CHECK (status IN (
                       'pending', 'confirmed', 'checked-in',
                       'checked-out', 'cancelled'
                     )),
    channel          varchar(60) NOT NULL CHECK (btrim(channel) <> ''),
    special_requests text,
    -- Rule 4: at least one night; booking cannot be after arrival.
    CONSTRAINT reservation_stay_dates CHECK (check_out_date > check_in_date),
    CONSTRAINT booking_before_stay    CHECK (booking_date <= check_in_date)
);

-- Identifying M:N bridge (Rules 2, 6, 9). Agreed rate is frozen at booking time.
CREATE TABLE room_reservation (
    res_id          integer NOT NULL
                    REFERENCES reservation (res_id)
                    ON UPDATE RESTRICT ON DELETE RESTRICT,
    room_id         integer NOT NULL
                    REFERENCES room (room_id)
                    ON UPDATE RESTRICT ON DELETE RESTRICT,
    num_guests      smallint NOT NULL CHECK (num_guests > 0),
    agreed_rate_mad numeric(10, 2) NOT NULL CHECK (agreed_rate_mad > 0),
    PRIMARY KEY (res_id, room_id)
);

-- ---------------------------------------------------------------------------
-- Payments: total / disjoint specialization (Rules 7, 8)
-- ---------------------------------------------------------------------------

CREATE TABLE payment (
    payment_id     integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    res_id         integer NOT NULL
                   REFERENCES reservation (res_id)
                   ON UPDATE RESTRICT ON DELETE RESTRICT,
    payment_date   date NOT NULL DEFAULT business_today()
                   CHECK (isfinite(payment_date)),
    amount_mad     numeric(10, 2) NOT NULL CHECK (amount_mad > 0),
    payment_method varchar(8) NOT NULL
                   CHECK (payment_method IN ('CARD', 'CASH', 'TRANSFER'))
);

CREATE TABLE card_payment (
    payment_id integer PRIMARY KEY
               REFERENCES payment (payment_id)
               ON UPDATE RESTRICT ON DELETE RESTRICT,
    card_brand varchar(40) NOT NULL CHECK (btrim(card_brand) <> ''),
    card_last4 varchar(4)  NOT NULL CHECK (card_last4 ~ '^[0-9]{4}$'),
    auth_code  varchar(40) NOT NULL CHECK (btrim(auth_code) <> '')
);

CREATE TABLE cash_payment (
    payment_id         integer PRIMARY KEY
                       REFERENCES payment (payment_id)
                       ON UPDATE RESTRICT ON DELETE RESTRICT,
    currency_code      varchar(3) NOT NULL CHECK (currency_code IN ('MAD', 'EUR')),
    amount_in_currency numeric(10, 2) NOT NULL CHECK (amount_in_currency > 0),
    receipt_no         varchar(40) NOT NULL CHECK (btrim(receipt_no) <> '')
);

CREATE TABLE transfer_payment (
    payment_id   integer PRIMARY KEY
                 REFERENCES payment (payment_id)
                 ON UPDATE RESTRICT ON DELETE RESTRICT,
    bank_name    varchar(80) NOT NULL CHECK (btrim(bank_name) <> ''),
    transfer_ref varchar(80) NOT NULL CHECK (btrim(transfer_ref) <> '')
);

-- ---------------------------------------------------------------------------
-- Indexes for the queries reception actually runs
-- ---------------------------------------------------------------------------

CREATE INDEX room_by_type                 ON room (room_type_id);
CREATE INDEX reservation_by_guest         ON reservation (guest_id);
CREATE INDEX reservation_by_status_dates  ON reservation (status, check_in_date, check_out_date);
CREATE INDEX allocation_by_room           ON room_reservation (room_id);
CREATE INDEX payment_by_reservation       ON payment (res_id);

COMMIT;
