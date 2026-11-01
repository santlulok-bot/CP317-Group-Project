"""Shared rules for rental dates, availability and pricing.

Used by both Search Cars (UI-1) and Reserve a Car (UI-2), so both pages
always agree on which cars are free and what a rental costs.
"""
from dataclasses import dataclass
from datetime import date

from flask import current_app

from .db import get_db


def today():
    fixed = current_app.config.get("FIXED_TODAY")
    return date.fromisoformat(fixed) if fixed else date.today()


@dataclass
class RentalDates:
    start: date
    end: date

    @property
    def days(self):
        return (self.end - self.start).days


def parse_dates(pickup, return_):
    """Check the pick-up and return dates a customer entered.

    Returns (RentalDates or None, list of error messages)."""
    errors = []
    if not pickup or not return_:
        return None, ["Choose both a pick-up date and a return date."]
    try:
        start = date.fromisoformat(pickup)
        end = date.fromisoformat(return_)
    except ValueError:
        return None, ["Dates must be in YYYY-MM-DD format."]

    if start < today():
        errors.append("Pick-up date can't be in the past.")
    if end <= start:
        errors.append("Return date must be after the pick-up date.")
    elif (end - start).days > current_app.config["MAX_RENTAL_DAYS"]:
        errors.append(f"Rentals can be at most {current_app.config['MAX_RENTAL_DAYS']} days.")
    if errors:
        return None, errors
    return RentalDates(start, end), []


# A car is free when it is marked available AND no confirmed reservation
# overlaps the requested dates. Two rentals overlap when one starts before
# the other ends. The return day counts as free, so a car returned on the
# 23rd can be picked up by someone else on the 23rd.
OVERLAP_SQL = """
    NOT EXISTS (
        SELECT 1 FROM reservations r
        WHERE r.car_id = c.id
          AND r.status = 'confirmed'
          AND r.start_date < :end
          AND r.end_date   > :start
    )
"""


def find_available_cars(dates, car_type=None, max_price_cents=None):
    sql = f"SELECT c.* FROM cars c WHERE c.status = 'available' AND {OVERLAP_SQL}"
    params = {"start": dates.start.isoformat(), "end": dates.end.isoformat()}
    if car_type:
        sql += " AND c.car_type = :car_type"
        params["car_type"] = car_type
    if max_price_cents is not None:
        sql += " AND c.price_per_day_cents <= :max_price"
        params["max_price"] = max_price_cents
    sql += " ORDER BY c.price_per_day_cents, c.make, c.model"
    return get_db().execute(sql, params).fetchall()


def is_car_available(car_id, dates, db=None):
    db = db or get_db()
    sql = f"SELECT 1 FROM cars c WHERE c.id = :car_id AND c.status = 'available' AND {OVERLAP_SQL}"
    params = {"car_id": car_id, "start": dates.start.isoformat(), "end": dates.end.isoformat()}
    return db.execute(sql, params).fetchone() is not None


def car_types():
    rows = get_db().execute("SELECT DISTINCT car_type FROM cars WHERE status != 'removed' ORDER BY car_type").fetchall()
    return [r["car_type"] for r in rows]


@dataclass
class Quote:
    days: int
    rate_cents: int
    subtotal_cents: int
    tax_cents: int
    total_cents: int


def price_quote(car, dates):
    subtotal = car["price_per_day_cents"] * dates.days
    tax = round(subtotal * current_app.config["TAX_RATE"])
    return Quote(dates.days, car["price_per_day_cents"], subtotal, tax, subtotal + tax)
