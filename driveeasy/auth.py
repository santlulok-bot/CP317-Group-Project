"""Log in / log out - PLACEHOLDER.

Zeeshan's ACC-1 story (registration and full login) replaces the routes
in this file. Keep these two names, because booking.py depends on them:

    g.user          - the logged-in user row, or None
    login_required  - decorator that sends guests to the login page
"""
import functools

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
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
            return redirect(safe_next(next_url))
    return render_template("auth/login.html", next_url=next_url)


@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("cars.search"))
