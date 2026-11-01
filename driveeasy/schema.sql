-- DriveEasy schema (shared contract between features).
--   users        - Zeeshan (ACC-1, ACC-4)
--   cars         - Aryan   (ADMIN-1.1)
--   reservations - used by search (UI-1) and booking (UI-2, Sprint 2)
-- Money is stored in cents to avoid rounding errors.

DROP TABLE IF EXISTS reservations;
DROP TABLE IF EXISTS cars;
DROP TABLE IF EXISTS users;

CREATE TABLE users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    first_name      TEXT NOT NULL,
    last_name       TEXT NOT NULL,
    email           TEXT NOT NULL UNIQUE,
    password_hash   TEXT NOT NULL,
    phone           TEXT,
    licence_number  TEXT,
    role            TEXT NOT NULL DEFAULT 'customer'
                    CHECK (role IN ('customer', 'staff', 'manager')),
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE cars (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    make                 TEXT NOT NULL,
    model                TEXT NOT NULL,
    car_type             TEXT NOT NULL,          -- SUV, Sedan, Compact, Minivan, Luxury
    seats                INTEGER NOT NULL,
    transmission         TEXT NOT NULL DEFAULT 'Automatic',
    price_per_day_cents  INTEGER NOT NULL CHECK (price_per_day_cents > 0),
    plate                TEXT NOT NULL UNIQUE,
    status               TEXT NOT NULL DEFAULT 'available'
                         CHECK (status IN ('available', 'unavailable', 'removed')),
                         -- 'removed' = taken out of the fleet. Kept (not deleted) so
                         -- past reservations still point at a real car.
    features             TEXT                    -- short comma-separated list
);

CREATE TABLE reservations (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_code    TEXT NOT NULL UNIQUE,        -- e.g. DE-10482, shown to the customer
    user_id         INTEGER NOT NULL REFERENCES users (id),
    car_id          INTEGER NOT NULL REFERENCES cars (id),
    start_date      TEXT NOT NULL,               -- pick-up date, YYYY-MM-DD
    end_date        TEXT NOT NULL,               -- return date, YYYY-MM-DD (car free again that day)
    days            INTEGER NOT NULL,
    subtotal_cents  INTEGER NOT NULL,
    tax_cents       INTEGER NOT NULL,
    total_cents     INTEGER NOT NULL,
    status          TEXT NOT NULL DEFAULT 'confirmed'
                    CHECK (status IN ('confirmed', 'cancelled')),
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (end_date > start_date)
);

CREATE INDEX idx_reservations_car_dates ON reservations (car_id, start_date, end_date);
CREATE INDEX idx_reservations_user ON reservations (user_id);
