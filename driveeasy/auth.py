"""Log in / log out - PLACEHOLDER.

Zeeshan's ACC-1 story (registration and full login) replaces the routes
in this file. Keep these names, because other features depend on them:

    g.user          - the logged-in user row, or None
    login_required  - decorator that sends guests to the login page
    staff_required  - decorator for staff-only pages (Manage Cars)
"""
import functools

from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from .db import get_db

bp = Blueprint("auth", __name__, url_prefix="/auth")


@bp.before_app_request
def load_logged_in_user():
    user_id = session.get("user_id")
    g.user = None
    if user_id is not None:
        g.user = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def login_required(view):
    @functools.wraps(view)
    def wrapped(**kwargs):
        if g.user is None:
            flash("Please log in to book a car.")
            return redirect(url_for("auth.login", next=request.full_path))
        return view(**kwargs)
    return wrapped


STAFF_ROLES = ("staff", "manager")


def staff_required(view):
    """Only staff and managers may open the page (used by ADMIN-1 Manage Cars).
    Zeeshan's ACC-4 owns role checks; keep this name if it is rewritten."""
    @functools.wraps(view)
    def wrapped(**kwargs):
        if g.user is None:
            flash("Please log in with a staff account.")
            return redirect(url_for("auth.login", next=request.full_path))
        if g.user["role"] not in STAFF_ROLES:
            abort(403)
        return view(**kwargs)
    return wrapped


def safe_next(target):
    """Only allow redirects back into this site (prevents open redirects)."""
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return url_for("cars.search")


@bp.route("/login", methods=("GET", "POST"))
def login():
    next_url = request.values.get("next", "")
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Incorrect email or password.")
        else:
            session.clear()
            session["user_id"] = user["id"]
            if not next_url and user["role"] in STAFF_ROLES:
                return redirect(url_for("staff.dashboard"))   # ACC-4.2: staff land on the Staff Dashboard
            return redirect(safe_next(next_url))
    return render_template("auth/login.html", next_url=next_url)


@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("cars.search"))
