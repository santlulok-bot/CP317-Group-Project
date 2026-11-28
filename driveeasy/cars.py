"""UI-1 Search Cars (Aryan) and UI-4 View Car Details (Santiago).

As a customer, I want to search for cars by type and by the dates I need
so that I can quickly find a car that works for my trip.
"""
import math

from flask import Blueprint, render_template, request

from .db import get_db
from .rental import car_types, find_available_cars, is_car_available, parse_dates, price_quote

bp = Blueprint("cars", __name__)


def parse_max_price(raw):
    """Max price per day in dollars -> cents. Returns (cents or None, error or None)."""
    if not raw:
        return None, None
    try:
        dollars = float(raw)
    except ValueError:
        return None, "Max price must be a number."
    if not math.isfinite(dollars):
        return None, "Max price must be a finite number."
    if dollars <= 0:
        return None, "Max price must be more than $0."
    cents = dollars * 100
    if not math.isfinite(cents) or cents >= 2 ** 63:
        return None, "Max price is too large."
    return round(cents), None


@bp.route("/search")
def search():
    form = {
        "pickup": request.args.get("pickup", ""),
        "return": request.args.get("return", ""),
        "type": request.args.get("type", ""),
        "max_price": request.args.get("max_price", ""),
    }
    types = car_types()
    searched = bool(form["pickup"] or form["return"])
    results, errors, dates = [], [], None

    if searched:
        dates, errors = parse_dates(form["pickup"], form["return"])
        max_cents, price_error = parse_max_price(form["max_price"])
        if price_error:
            errors.append(price_error)
        if form["type"] and form["type"] not in types:
            errors.append("Choose a car type from the list.")
        if not errors:
            results = find_available_cars(dates, form["type"] or None, max_cents)

    return render_template(
        "cars/search.html", form=form, types=types, searched=searched,
        errors=errors, results=results, dates=dates,
    )


@bp.route("/cars/<int:car_id>")
def detail(car_id):
    """UI-4 View Car Details (Santiago).

    As a customer, I want to see a car's details so that I can decide whether to book it.
    Removed cars and unknown ids show a "car not found" page (UI-4.3).
    """
    car = get_db().execute("SELECT * FROM cars WHERE id = ?", (car_id,)).fetchone()
    if car is None or car["status"] == "removed":
        return render_template("cars/not_found.html"), 404

    pickup, return_ = request.args.get("pickup", ""), request.args.get("return", "")
    dates, errors, quote, available = None, [], None, None
    if pickup or return_:
        dates, errors = parse_dates(pickup, return_)
        if dates:
            available = is_car_available(car_id, dates)
            quote = price_quote(car, dates)

    features = [f.strip() for f in (car["features"] or "").split(",") if f.strip()]
    return render_template(
        "cars/detail.html", car=car, features=features, dates=dates,
        errors=errors, quote=quote, available=available, pickup=pickup, return_=return_,
    )
