"""ADMIN-1 Manage Cars (Aryan).

As a staff member, I want to add, edit and remove cars in the system so that
customers only see cars that are actually available to rent.
"""
import math
import re

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from .auth import staff_required
from .db import get_db
from .rental import today
from .security import check_csrf

bp = Blueprint("staff", __name__, url_prefix="/staff")

CAR_TYPES = ["SUV", "Sedan", "Compact", "Minivan", "Luxury"]
TRANSMISSIONS = ["Automatic", "Manual"]
STATUSES = ["available", "unavailable"]          # 'removed' is only set by the Remove button
PLATE_RE = re.compile(r"^[A-Z0-9-]{2,10}$")
MAX_PRICE_DOLLARS = 1000


def get_car_or_404(car_id):
    car = get_db().execute("SELECT * FROM cars WHERE id = ?", (car_id,)).fetchone()
    if car is None or car["status"] == "removed":
        abort(404)
    return car


def validate_car(form, car_id=None):
    """Check the add/edit form. Returns (clean values, {field: error message})."""
    errors = {}
    data = {
        "make": form.get("make", "").strip(),
        "model": form.get("model", "").strip(),
        "car_type": form.get("car_type", ""),
        "transmission": form.get("transmission", ""),
        "plate": form.get("plate", "").strip().upper(),
        "status": form.get("status", ""),
        "features": form.get("features", "").strip(),
    }

    for field, label in (("make", "Make"), ("model", "Model")):
        if not data[field]:
            errors[field] = f"{label} is required."
        elif len(data[field]) > 40:
            errors[field] = f"{label} must be 40 characters or fewer."

    if data["car_type"] not in CAR_TYPES:
        errors["car_type"] = "Choose a car type."
    if data["transmission"] not in TRANSMISSIONS:
        errors["transmission"] = "Choose a transmission."
    if data["status"] not in STATUSES:
        errors["status"] = "Choose a status."
    if len(data["features"]) > 200:
        errors["features"] = "Features must be 200 characters or fewer."

    try:
        seats = int(form.get("seats", ""))
        if not 1 <= seats <= 15:
            raise ValueError
        data["seats"] = seats
    except ValueError:
        errors["seats"] = "Seats must be a whole number from 1 to 15."

    raw_price = form.get("price", "").strip().lstrip("$")
    try:
        price = float(raw_price)
        if not math.isfinite(price):
            raise ValueError
        cents = round(price * 100)
    except ValueError:
        errors["price"] = "Daily rate must be a number, e.g. 45 or 45.99."
    else:
        if price <= 0:
            errors["price"] = "Daily rate must be more than $0."
        elif cents < 1:
            errors["price"] = "Daily rate must be at least $0.01."
        elif price > MAX_PRICE_DOLLARS:
            errors["price"] = f"Daily rate can't be more than ${MAX_PRICE_DOLLARS}."
        else:
            data["price_per_day_cents"] = cents

    if not data["plate"]:
        errors["plate"] = "Licence plate is required."
    elif not PLATE_RE.match(data["plate"]):
        errors["plate"] = "Plate can only use letters, numbers and dashes (2-10 characters)."
    else:
        clash = get_db().execute(
            "SELECT id FROM cars WHERE plate = ? AND id IS NOT ?", (data["plate"], car_id)
        ).fetchone()
        if clash:
            errors["plate"] = "Another car already has this licence plate."

    return data, errors


def form_values(car=None, form=None):
    """Values to show in the form: what the user typed, else the saved car, else blanks."""
    if form is not None:
        return {k: form.get(k, "") for k in
                ("make", "model", "car_type", "seats", "transmission", "price", "plate", "status", "features")}
    if car is not None:
        return {
            "make": car["make"], "model": car["model"], "car_type": car["car_type"],
            "seats": car["seats"], "transmission": car["transmission"],
            "price": f"{car['price_per_day_cents'] / 100:.2f}", "plate": car["plate"],
            "status": car["status"], "features": car["features"] or "",
        }
    return {"make": "", "model": "", "car_type": "", "seats": "5", "transmission": "Automatic",
            "price": "", "plate": "", "status": "available", "features": ""}


@bp.route("/")
@staff_required
def dashboard():
    """ADMIN-1.2 Staff Dashboard car list."""
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    sql = ("SELECT c.*, (SELECT COUNT(*) FROM reservations r WHERE r.car_id = c.id"
           " AND r.status = 'confirmed' AND r.end_date > ?) AS upcoming"
           " FROM cars c WHERE status != 'removed'")
    params = [today().isoformat()]
    if q:
        sql += " AND (make LIKE ? OR model LIKE ? OR plate LIKE ?)"
        params += [f"%{q}%"] * 3
    if status in STATUSES:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY make, model"
    db = get_db()
    cars = db.execute(sql, params).fetchall()
    counts = db.execute(
        "SELECT COUNT(*) AS total, SUM(status = 'available') AS available,"
        " SUM(status = 'unavailable') AS unavailable FROM cars WHERE status != 'removed'"
    ).fetchone()
    return render_template("staff/dashboard.html", cars=cars, counts=counts, q=q, status=status)


@bp.route("/cars/new", methods=("GET", "POST"))
@staff_required
def add_car():
    """ADMIN-1.3 Add car form."""
    errors = {}
    if request.method == "POST":
        check_csrf()
        data, errors = validate_car(request.form)
        if not errors:
            db = get_db()
            db.execute(
                "INSERT INTO cars (make, model, car_type, seats, transmission, price_per_day_cents,"
                " plate, status, features) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (data["make"], data["model"], data["car_type"], data["seats"], data["transmission"],
                 data["price_per_day_cents"], data["plate"], data["status"], data["features"] or None),
            )
            db.commit()
            flash(f"{data['make']} {data['model']} ({data['plate']}) was added.")
            return redirect(url_for("staff.dashboard"))
    values = form_values(form=request.form) if request.method == "POST" else form_values()
    return render_template("staff/car_form.html", mode="add", values=values, errors=errors,
                           car_types=CAR_TYPES, transmissions=TRANSMISSIONS, statuses=STATUSES)


@bp.route("/cars/<int:car_id>/edit", methods=("GET", "POST"))
@staff_required
def edit_car(car_id):
    """ADMIN-1.3 Edit car form."""
    car = get_car_or_404(car_id)
    errors = {}
    if request.method == "POST":
        check_csrf()
        data, errors = validate_car(request.form, car_id=car_id)
        if not errors:
            db = get_db()
            db.execute(
                "UPDATE cars SET make = ?, model = ?, car_type = ?, seats = ?, transmission = ?,"
                " price_per_day_cents = ?, plate = ?, status = ?, features = ? WHERE id = ?",
                (data["make"], data["model"], data["car_type"], data["seats"], data["transmission"],
                 data["price_per_day_cents"], data["plate"], data["status"], data["features"] or None, car_id),
            )
            db.commit()
            flash(f"{data['make']} {data['model']} was updated.")
            if car["status"] == "available" and data["status"] == "unavailable":
                warn_about_upcoming(car_id)
            return redirect(url_for("staff.dashboard"))
    values = form_values(form=request.form) if request.method == "POST" else form_values(car=car)
    return render_template("staff/car_form.html", mode="edit", car=car, values=values, errors=errors,
                           car_types=CAR_TYPES, transmissions=TRANSMISSIONS, statuses=STATUSES)


def upcoming_bookings(car_id):
    return get_db().execute(
        "SELECT COUNT(*) FROM reservations WHERE car_id = ? AND status = 'confirmed' AND end_date > ?",
        (car_id, today().isoformat()),
    ).fetchone()[0]


@bp.route("/cars/<int:car_id>/remove", methods=("GET", "POST"))
@staff_required
def remove_car(car_id):
    """ADMIN-1.4 Remove car, with a confirmation step.

    The car is marked 'removed' instead of deleted, so past bookings keep their
    history. It disappears from the staff list, customer search and car details."""
    car = get_car_or_404(car_id)
    upcoming = upcoming_bookings(car_id)
    if request.method == "POST":
        check_csrf()
        if upcoming:
            flash("This car has upcoming bookings, so it can't be removed yet. "
                  "Mark it Unavailable instead to stop new bookings.")
            return redirect(url_for("staff.remove_car", car_id=car_id))
        db = get_db()
        db.execute("UPDATE cars SET status = 'removed' WHERE id = ?", (car_id,))
        db.commit()
        flash(f"{car['make']} {car['model']} ({car['plate']}) was removed.")
        return redirect(url_for("staff.dashboard"))
    return render_template("staff/remove.html", car=car, upcoming=upcoming)


# --- ADMIN-2 Update Car Availability (Santiago) -----------------------------
#
# As a staff member, I want to mark a car as available or unavailable so that
# cars in repair or maintenance are not offered to customers.
#
# Customer search and booking already only use cars with status 'available'
# (rental.find_available_cars / is_car_available), so flipping the status is
# enough to hide or show a car everywhere. Existing bookings are NOT cancelled
# automatically: staff get a warning and decide what to do with the customer.

def upcoming_booking_list(car_id):
    return get_db().execute(
        "SELECT r.booking_code, r.start_date, r.end_date, u.first_name, u.last_name"
        " FROM reservations r JOIN users u ON u.id = r.user_id"
        " WHERE r.car_id = ? AND r.status = 'confirmed' AND r.end_date > ?"
        " ORDER BY r.start_date",
        (car_id, today().isoformat()),
    ).fetchall()


def warn_about_upcoming(car_id):
    n = upcoming_bookings(car_id)
    if n:
        flash(f"Heads up: this car still has {n} upcoming booking{'' if n == 1 else 's'}. "
              "They were kept - contact the customer or move them to another car.")


@bp.route("/cars/<int:car_id>/status", methods=("POST",))
@staff_required
def set_status(car_id):
    """ADMIN-2.1 / 2.2 Switch a car between Available and Unavailable.

    Marking a car Unavailable when it has upcoming bookings shows a warning
    page first (ADMIN-2.3); staff must confirm before the change is saved."""
    check_csrf()
    car = get_car_or_404(car_id)
    new_status = request.form.get("status", "")
    if new_status not in STATUSES:
        abort(400, "Choose a status.")
    if car["status"] == new_status:
        flash(f"{car['make']} {car['model']} is already {new_status}.")
        return redirect(url_for("staff.dashboard"))

    if new_status == "unavailable" and request.form.get("confirm") != "yes":
        upcoming = upcoming_booking_list(car_id)
        if upcoming:
            return render_template("staff/status.html", car=car, new_status=new_status, upcoming=upcoming)

    db = get_db()
    db.execute("UPDATE cars SET status = ? WHERE id = ?", (new_status, car_id))
    db.commit()
    if new_status == "unavailable":
        flash(f"{car['make']} {car['model']} ({car['plate']}) is now Unavailable "
              "and hidden from customer search.")
    else:
        flash(f"{car['make']} {car['model']} ({car['plate']}) is now Available "
              "and shows in customer search again.")
    return redirect(url_for("staff.dashboard"))
