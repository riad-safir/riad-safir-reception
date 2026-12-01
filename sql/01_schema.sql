BEGIN;

CREATE SCHEMA IF NOT EXISTS myriad;
SET LOCAL search_path TO myriad, pg_catalog;

-- Casablanca date not laptop timezone
CREATE OR REPLACE FUNCTION business_today()
RETURNS date
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
  SELECT (CURRENT_TIMESTAMP AT TIME ZONE 'Africa/Casablanca')::date;
$$;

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

CREATE TABLE room_rate (
    room_type_id     integer NOT NULL
                     REFERENCES room_type (room_type_id)
                     ON UPDATE RESTRICT ON DELETE RESTRICT,
    rate_start_date  date NOT NULL CHECK (isfinite(rate_start_date)),
    nightly_rate_mad numeric(10, 2) NOT NULL
                     CHECK (nightly_rate_mad > 0),
    PRIMARY KEY (room_type_id, rate_start_date)
);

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
    hold_until       timestamptz,
    CONSTRAINT reservation_stay_dates CHECK (check_out_date > check_in_date),
    CONSTRAINT booking_before_stay    CHECK (booking_date <= check_in_date)
);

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

CREATE TABLE card_brand (
    brand_name varchar(40) PRIMARY KEY
               CHECK (btrim(brand_name) <> '')
);

CREATE TABLE bank (
    bank_name varchar(80) PRIMARY KEY
              CHECK (btrim(bank_name) <> '')
);

CREATE TABLE payment (
    payment_id     integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    res_id         integer NOT NULL
                   REFERENCES reservation (res_id)
                   ON UPDATE RESTRICT ON DELETE RESTRICT,
    payment_date   date NOT NULL DEFAULT business_today()
                   CHECK (isfinite(payment_date)),
    amount_mad     numeric(10, 2) NOT NULL
                   CHECK (amount_mad > 0 AND amount_mad <= 1000000),
    payment_method varchar(8) NOT NULL
                   CHECK (payment_method IN ('CARD', 'CASH', 'TRANSFER'))
);

CREATE TABLE card_payment (
    payment_id integer PRIMARY KEY
               REFERENCES payment (payment_id)
               ON UPDATE RESTRICT ON DELETE RESTRICT,
    card_brand varchar(40) NOT NULL
               REFERENCES card_brand (brand_name)
               ON UPDATE RESTRICT ON DELETE RESTRICT,
    card_last4 varchar(4)  NOT NULL
               CHECK (card_last4 ~ '^[0-9]{4}$'),
    auth_code  varchar(40) NOT NULL
               CHECK (auth_code ~ '^[A-Za-z0-9-]{4,40}$')
);

CREATE TABLE cash_payment (
    payment_id         integer PRIMARY KEY
                       REFERENCES payment (payment_id)
                       ON UPDATE RESTRICT ON DELETE RESTRICT,
    currency_code      varchar(3) NOT NULL DEFAULT 'MAD'
                       CHECK (currency_code IN ('MAD', 'EUR')),
    amount_in_currency numeric(10, 2) NOT NULL
                       CHECK (amount_in_currency > 0 AND amount_in_currency <= 1000000),
    receipt_no         varchar(40) NOT NULL
                       CHECK (receipt_no ~ '^[A-Za-z0-9-]{3,40}$')
);

CREATE TABLE transfer_payment (
    payment_id   integer PRIMARY KEY
                 REFERENCES payment (payment_id)
                 ON UPDATE RESTRICT ON DELETE RESTRICT,
    bank_name    varchar(80) NOT NULL
                 REFERENCES bank (bank_name)
                 ON UPDATE RESTRICT ON DELETE RESTRICT,
    transfer_ref varchar(80) NOT NULL
                 CHECK (transfer_ref ~ '^[A-Za-z0-9-]{4,80}$')
);

CREATE INDEX room_by_type                 ON room (room_type_id);
CREATE INDEX reservation_by_guest         ON reservation (guest_id);
CREATE INDEX reservation_by_status_dates  ON reservation (status, check_in_date, check_out_date);
CREATE INDEX allocation_by_room           ON room_reservation (room_id);
CREATE INDEX payment_by_reservation       ON payment (res_id);

COMMIT;
