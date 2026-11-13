"""ACC-3 View Rental History - "My Bookings" (Aryan, Sprint 2).

As a customer, I want to view and filter my past and upcoming rentals by date
so that I can keep track of my bookings and what I have spent.

Integration notes for teammates:
  * Bookings are created by UI-2 (booking.py); this page only reads them.
  * UI-3 Cancel a Booking: add a route to THIS blueprint named `cancel`, e.g.
        @bp.route("/my-bookings/<code>/cancel", methods=("GET", "POST"))
        def cancel(code): ...
    and a Cancel button appears on every upcoming booking automatically.
  * Cancelling = set reservations.status to 'cancelled'. Cancelled bookings
    move to the Past tab and are left out of "total spent".
"""
from datetime import date

import click
from flask import Blueprint, g, render_template, request

from .auth import login_required
from .db import get_db
from .rental import today

bp = Blueprint("bookings", __name__)

TABS = ("upcoming", "past")


def parse_filter_date(raw, label):
    if not raw:
        return None, None
    try:
        return date.fromisoformat(raw), None
    except ValueError:
        return None, f"{label} date must be a valid date."


@bp.route("/my-bookings")
@login_required
def my_bookings():
    tab = request.args.get("tab", "upcoming")
    if tab not in TABS:
        tab = "upcoming"
    raw_from, raw_to = request.args.get("from", ""), request.args.get("to", "")

    errors = []
    date_from, err = parse_filter_date(raw_from, "From")
    if err:
        errors.append(err)
    date_to, err = parse_filter_date(raw_to, "To")
    if err:
        errors.append(err)
    if date_from and date_to and date_to < date_from:
        errors.append("The 'To' date must be on or after the 'From' date.")

    now = today().isoformat()
    # Only ever this customer's bookings (privacy).
    sql = ("SELECT r.*, c.make, c.model, c.car_type FROM reservations r"
           " JOIN cars c ON c.id = r.car_id WHERE r.user_id = :uid")
    params = {"uid": g.user["id"], "now": now}

    # Upcoming = confirmed and not yet returned. Past = returned or cancelled.
    if tab == "upcoming":
        sql += " AND r.status = 'confirmed' AND r.end_date > :now"
        order = " ORDER BY r.start_date ASC"
    else:
        sql += " AND (r.status = 'cancelled' OR r.end_date <= :now)"
        order = " ORDER BY r.start_date DESC"

    # Date filter: show rentals that overlap the chosen range.
    if not errors:
        if date_from:
            sql += " AND r.end_date >= :dfrom"
            params["dfrom"] = date_from.isoformat()
        if date_to:
            sql += " AND r.start_date <= :dto"
            params["dto"] = date_to.isoformat()

    rows = [] if errors else get_db().execute(sql + order, params).fetchall()
    spent_cents = sum(r["total_cents"] for r in rows if r["status"] == "confirmed")

    counts = get_db().execute(
        "SELECT SUM(status = 'confirmed' AND end_date > :now) AS upcoming,"
        " SUM(status = 'cancelled' OR end_date <= :now) AS past"
        " FROM reservations WHERE user_id = :uid", params,
    ).fetchone()

    return render_template(
        "bookings/my_bookings.html", tab=tab, rows=rows, errors=errors,
        raw_from=raw_from, raw_to=raw_to, filtered=bool(raw_from or raw_to),
        spent_cents=spent_cents, counts=counts, today=now,
        filter_args={k: v for k, v in (("from", raw_from), ("to", raw_to)) if v},
    )


@bp.cli.command("seed-demo")
def seed_demo():
    """Add sample past, upcoming and cancelled bookings for the demo customer.

    Run after init-db:  flask --app driveeasy bookings seed-demo
    """
    from datetime import timedelta

    db = get_db()
    user = db.execute("SELECT id FROM users WHERE email = 'alex@example.com'").fetchone()
    if user is None:
        click.echo("Run 'flask --app driveeasy init-db --demo' first.")
        return
    t = date.today()
    samples = [  # (code, car_id, start offset, days, rate cents, status)
        ("DE-20101", 5, -60, 3, 4500, "confirmed"),   # Honda Civic, 2 months ago
        ("DE-20102", 8, -25, 4, 8900, "confirmed"),   # Chrysler Pacifica, last month
        ("DE-20103", 1, -10, 2, 7200, "cancelled"),   # Toyota RAV4, cancelled
        ("DE-20104", 6, 7, 3, 4300, "confirmed"),     # Toyota Corolla, next week
        ("DE-20105", 9, 30, 2, 12900, "confirmed"),   # BMW 3 Series, next month
    ]
    for code, car_id, offset, days, rate, status in samples:
        start = t + timedelta(days=offset)
        sub = rate * days
        tax = round(sub * 0.13)
        db.execute(
            "INSERT OR IGNORE INTO reservations (booking_code, user_id, car_id, start_date, end_date,"
            " days, subtotal_cents, tax_cents, total_cents, status) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (code, user["id"], car_id, start.isoformat(), (start + timedelta(days=days)).isoformat(),
             days, sub, tax, sub + tax, status),
        )
    db.commit()
    click.echo("Added 5 sample bookings for alex@example.com.")
