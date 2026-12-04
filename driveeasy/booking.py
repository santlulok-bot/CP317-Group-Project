"""UI-2 Reserve a Car (Aryan).

As a customer, I want to book a car for my dates so that I know it will be
waiting for me when I go to pick it up.
"""
import secrets
import sqlite3
from typing import Any

from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for

from .auth import login_required
from .db import get_db
from .rental import is_car_available, parse_dates, price_quote
from .security import check_csrf

bp = Blueprint("booking", __name__, url_prefix="/book")


def get_car_or_404(car_id):
    car = get_db().execute("SELECT * FROM cars WHERE id = ?", (car_id,)).fetchone()
    if car is None or car["status"] == "removed":
        abort(404)
    return car


def new_booking_code(db):
    while True:
        code = f"DE-{10000 + secrets.randbelow(90000)}"
        if db.execute("SELECT 1 FROM reservations WHERE booking_code = ?", (code,)).fetchone() is None:
            return code


@bp.route("/<int:car_id>", methods=("GET", "POST"))
@login_required
def new(car_id):
    car = get_car_or_404(car_id)
    values = request.form if request.method == "POST" else request.args
    pickup = values.get("pickup", "")
    return_ = values.get("return", "")
    dates, errors = parse_dates(pickup, return_)

    if dates is None:
        for e in errors:
            flash(e)
        return redirect(url_for("cars.detail", car_id=car_id))

    quote = price_quote(car, dates)
    quote_key = f"{car_id}:{pickup}:{return_}"
    date_args: dict[str, Any] = {"pickup": pickup, "return": return_}

    if request.method == "POST":
        check_csrf()
        db = get_db()
        try:
            # Lock the database while we re-check and save, so two customers
            # can't book the same car for overlapping dates at the same moment.
            db.execute("BEGIN IMMEDIATE")
            if not is_car_available(car_id, dates, db):
                db.rollback()
                flash("Sorry, this car was just booked for those dates. Please choose another car.")
                return redirect(url_for("cars.search", **date_args))
            # Staff may have edited the rate while the customer was reviewing.
            car = db.execute("SELECT * FROM cars WHERE id = ?", (car_id,)).fetchone()
            quote = price_quote(car, dates)
            reviewed_total = session.get("booking_quotes", {}).get(quote_key)
            # The review form carries the total the customer actually saw, so a
            # stale form is caught even if its session entry was evicted.
            posted_total = request.form.get("reviewed_total", "").strip()
            if posted_total:
                try:
                    reviewed_total = int(posted_total)
                except ValueError:
                    reviewed_total = -1
            if reviewed_total is not None and reviewed_total != quote.total_cents:
                db.rollback()
                flash("The rental price changed. Please review the updated total before confirming.")
                return redirect(url_for("booking.new", car_id=car_id, **date_args))
            code = new_booking_code(db)
            db.execute(
                "INSERT INTO reservations (booking_code, user_id, car_id, start_date, end_date,"
                " days, subtotal_cents, tax_cents, total_cents, status)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmed')",
                (code, g.user["id"], car_id, dates.start.isoformat(), dates.end.isoformat(),
                 quote.days, quote.subtotal_cents, quote.tax_cents, quote.total_cents),
            )
            db.commit()
        except sqlite3.Error:
            db.rollback()
            flash("Something went wrong saving your booking. Please try again.")
            return redirect(url_for("booking.new", car_id=car_id, **date_args))
        quotes = session.get("booking_quotes", {})
        quotes.pop(quote_key, None)
        session["booking_quotes"] = quotes
        return redirect(url_for("booking.confirmation", code=code))

    if not is_car_available(car_id, dates):
        flash("This car isn't available for those dates. Please choose another car.")
        return redirect(url_for("cars.search", **date_args))

    quotes = session.get("booking_quotes", {})
    quotes.pop(quote_key, None)
    quotes[quote_key] = quote.total_cents
    session["booking_quotes"] = dict(list(quotes.items())[-8:])
    return render_template("booking/new.html", car=car, dates=dates, quote=quote,
                           pickup=pickup, return_=return_)


@bp.route("/confirmation/<code>")
@login_required
def confirmation(code):
    booking = get_db().execute(
        "SELECT r.*, c.make, c.model, c.car_type FROM reservations r"
        " JOIN cars c ON c.id = r.car_id WHERE r.booking_code = ?",
        (code,),
    ).fetchone()
    # Customers can only see their own bookings (privacy, ACC-1).
    if booking is None or booking["user_id"] != g.user["id"]:
        abort(404)
    return render_template("booking/confirmation.html", booking=booking)
