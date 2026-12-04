"""Manager reports (Sprint 3).

REP-1 Daily Rental Summary (Santiago)
    As a rental manager, I want to see a daily summary of cars rented out and
    returned so that I can plan staffing and vehicle cleaning.

REP-2 Vehicle Demand Report (Zeeshan)
    As a rental manager, I want car types ranked by booked rental count for
    an inclusive pick-up date range so that I can understand fleet demand.

REP-3 Customer Preference Report (Aryan)
    As a rental manager, I want to see trends in customers' preferred car types
    and rental lengths so that I can offer promotions that match demand.

SYS-1.1: every report sits under /staff/reports and uses manager_required
(ACC-4 role check), so staff and customers get 403 even by typing the URL.

Only confirmed bookings are counted. Cancelled bookings stay in the database
(UI-3) but are left out of every report.
"""
from datetime import date, timedelta

from flask import Blueprint, render_template, request

from .auth import manager_required
from .db import get_db
from .rental import today

bp = Blueprint("reports", __name__, url_prefix="/staff/reports")

# REP-3 privacy rule: any group with fewer rentals than this is hidden, so a
# single customer's rental can never be picked out of the report.
MIN_GROUP_SIZE = 3
DEFAULT_RANGE_DAYS = 90
MAX_RANGE_DAYS = 366

LENGTH_BUCKETS = [  # (label, min days, max days or None)
    ("1-2 days", 1, 2),
    ("3-6 days", 3, 6),
    ("7-13 days", 7, 13),
    ("14+ days", 14, None),
]

# Shown on the Reports page; a report only appears once its route exists.
REPORTS = [
    ("reports.daily", "REP-1", "Daily Rental Summary",
     "Cars picked up and returned on a chosen day, for staffing and cleaning."),
    ("reports.demand", "REP-2", "Vehicle Demand Report",
     "Car types ranked by number of rentals."),
    ("reports.preferences", "REP-3", "Customer Preference Report",
     "Popular car types and rental lengths, grouped and anonymous."),
]


def parse_day(raw, label):
    """Returns (date or None, error or None). Empty input means 'not given'."""
    if not raw:
        return None, None
    try:
        return date.fromisoformat(raw), None
    except ValueError:
        return None, f"{label} must be a valid date (YYYY-MM-DD)."


@bp.route("/")
@manager_required
def index():
    return render_template("reports/index.html", reports=REPORTS)


# --- REP-1 Daily Rental Summary (Santiago) --------------------------------

def daily_summary(day):
    """Confirmed pick-ups (start_date) and returns (end_date) on one day."""
    db = get_db()
    sql = ("SELECT r.booking_code, r.start_date, r.end_date, r.days,"
           " c.make, c.model, c.plate, c.car_type,"
           " u.first_name, substr(u.last_name, 1, 1) AS last_initial"
           " FROM reservations r"
           " JOIN cars c ON c.id = r.car_id"
           " JOIN users u ON u.id = r.user_id"
           " WHERE r.status = 'confirmed' AND r.{col} = ?"
           " ORDER BY c.make, c.model, r.booking_code")
    pickups = db.execute(sql.format(col="start_date"), (day.isoformat(),)).fetchall()
    returns = db.execute(sql.format(col="end_date"), (day.isoformat(),)).fetchall()
    return pickups, returns


@bp.route("/daily")
@manager_required
def daily():
    raw = request.args.get("date", "")
    day, error = parse_day(raw, "Date")
    if day is None and error is None:
        day = today()
    pickups, returns = ([], []) if error else daily_summary(day)
    return render_template(
        "reports/daily.html", day=day, raw=raw or (day.isoformat() if day else ""),
        error=error, pickups=pickups, returns=returns,
        prev_day=(day - timedelta(days=1)).isoformat() if day and day > date.min else None,
        next_day=(day + timedelta(days=1)).isoformat() if day and day < date.max else None,
    ), (400 if error else 200)


# --- REP-3 Customer Preference Report (Aryan) -----------------------------

def parse_range(raw_from, raw_to):
    """Returns (start, end, errors). Defaults to the last 90 days up to today."""
    errors = []
    start, err = parse_day(raw_from, "From date")
    if err:
        errors.append(err)
    end, err = parse_day(raw_to, "To date")
    if err:
        errors.append(err)
    if errors:
        return None, None, errors
    end = end or today()
    start = start or end - timedelta(days=DEFAULT_RANGE_DAYS - 1)
    if end < start:
        errors.append("The 'To' date must be on or after the 'From' date.")
    elif (end - start).days + 1 > MAX_RANGE_DAYS:
        errors.append(f"Choose a range of at most {MAX_RANGE_DAYS} days.")
    return start, end, errors


def hide_small(rows, total):
    """Apply the anonymity rule: small groups keep their label but no numbers."""
    out = []
    for label, rentals, avg_days in rows:
        hidden = rentals < MIN_GROUP_SIZE
        out.append({
            "label": label,
            "hidden": hidden,
            "rentals": None if hidden else rentals,
            "share": None if hidden or not total else round(100 * rentals / total),
            "avg_days": None if hidden or avg_days is None else round(avg_days, 1),
        })
    return out


def preference_summary(start, end):
    """Grouped figures only: no customer id, name or email is ever selected."""
    db = get_db()
    params = {"start": start.isoformat(), "end": end.isoformat()}
    where = "r.status = 'confirmed' AND r.start_date BETWEEN :start AND :end"

    totals = db.execute(
        f"SELECT COUNT(*) AS rentals, AVG(r.days) AS avg_days FROM reservations r WHERE {where}",
        params).fetchone()
    total = totals["rentals"]

    by_type = db.execute(
        f"SELECT c.car_type, COUNT(*) AS rentals, AVG(r.days) AS avg_days"
        f" FROM reservations r JOIN cars c ON c.id = r.car_id WHERE {where}"
        f" GROUP BY c.car_type ORDER BY rentals DESC, c.car_type", params).fetchall()

    buckets = []
    for label, low, high in LENGTH_BUCKETS:
        cond = "r.days >= :low" + ("" if high is None else " AND r.days <= :high")
        row = db.execute(
            f"SELECT COUNT(*) AS rentals FROM reservations r WHERE {where} AND {cond}",
            {**params, "low": low, "high": high}).fetchone()
        buckets.append((label, row["rentals"], None))

    types = hide_small([(r["car_type"], r["rentals"], r["avg_days"]) for r in by_type], total)
    lengths = hide_small(buckets, total)
    shown = [t for t in types if not t["hidden"]]
    return {
        "total": total,
        "enough_data": total >= MIN_GROUP_SIZE,
        "avg_days": round(totals["avg_days"], 1) if total >= MIN_GROUP_SIZE else None,
        "types": types,
        "lengths": lengths,
        "top_type": shown[0]["label"] if shown else None,
    }


@bp.route("/preferences")
@manager_required
def preferences():
    raw_from, raw_to = request.args.get("from", ""), request.args.get("to", "")
    start, end, errors = parse_range(raw_from, raw_to)
    summary = None if errors else preference_summary(start, end)
    return render_template(
        "reports/preferences.html", errors=errors, summary=summary,
        raw_from=raw_from or (start.isoformat() if start else ""),
        raw_to=raw_to or (end.isoformat() if end else ""),
        start=start, end=end, min_group=MIN_GROUP_SIZE,
    ), (400 if errors else 200)


# --- REP-2 Vehicle Demand Report (Zeeshan) --------------------------------

def demand_summary(start, end):
    """Count confirmed bookings by pick-up date and car type, without PII.

    Each booking counts once, not once per occupied day. REP-3's small-group
    threshold does not apply to these fleet demand counts.
    """
    rows = get_db().execute(
        "SELECT c.car_type, COUNT(*) AS rentals"
        " FROM reservations r JOIN cars c ON c.id = r.car_id"
        " WHERE r.status = 'confirmed' AND r.start_date BETWEEN ? AND ?"
        " GROUP BY c.car_type ORDER BY rentals DESC, c.car_type ASC",
        (start.isoformat(), end.isoformat()),
    ).fetchall()
    total = sum(row["rentals"] for row in rows)
    types = [{"label": row["car_type"], "rentals": row["rentals"],
              "share": round(100 * row["rentals"] / total, 1)} for row in rows]
    return {
        "total": total,
        "types": types,
        "top_type": types[0]["label"] if types else None,
        "max_rentals": types[0]["rentals"] if types else 0,
    }


@bp.route("/demand")
@manager_required
def demand():
    raw_from, raw_to = request.args.get("from", ""), request.args.get("to", "")
    start, end, errors = parse_range(raw_from, raw_to)
    summary = None if errors else demand_summary(start, end)
    return render_template(
        "reports/demand.html", errors=errors, summary=summary,
        raw_from=raw_from or (start.isoformat() if start else ""),
        raw_to=raw_to or (end.isoformat() if end else ""),
        start=start, end=end,
    ), (400 if errors else 200)
