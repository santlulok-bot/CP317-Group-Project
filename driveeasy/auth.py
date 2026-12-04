"""ACC-1 Create Customer Account and ACC-4 Staff and Manager Sign-In (Zeeshan).

Registration, log in / log out and role checks. Validation rules come from
Zeeshan's backend package (normalised email, 8-128 character password,
salted password hashes, duplicate emails rejected, one generic login error).
Other features depend on these names:

    g.user          - the logged-in user row, or None
    login_required  - decorator that sends guests to the login page
    staff_required  - decorator for staff-only pages (Manage Cars)
"""
import functools
import re

from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db
from .security import check_csrf

bp = Blueprint("auth", __name__, url_prefix="/auth")
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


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
    """ACC-4.3: only staff and managers may open the page (used by ADMIN-1 Manage Cars)."""
    @functools.wraps(view)
    def wrapped(**kwargs):
        if g.user is None:
            flash("Please log in with a staff account.")
            return redirect(url_for("auth.login", next=request.full_path))
        if g.user["role"] not in STAFF_ROLES:
            abort(403)
        return view(**kwargs)
    return wrapped


def manager_required(view):
    """ACC-4 / REP-1 to REP-3: only managers may open the report pages."""
    @functools.wraps(view)
    def wrapped(**kwargs):
        if g.user is None:
            flash("Please log in with a manager account.")
            return redirect(url_for("auth.login", next=request.full_path))
        if g.user["role"] != "manager":
            abort(403)
        return view(**kwargs)
    return wrapped


def safe_next(target):
    """Only allow redirects back into this site (prevents open redirects)."""
    if target and target.startswith("/") and not target.startswith("//"):
        # Browsers strip tabs/newlines and treat backslashes like slashes, so
        # "/\t/evil.example" would otherwise leave the site.
        if "\\" not in target and not any(ord(ch) < 32 or ord(ch) == 127 for ch in target):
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


def validate_registration(form):
    """ACC-1.2: check every field. Returns (values, errors)."""
    values = {
        "first_name": form.get("first_name", "").strip(),
        "last_name": form.get("last_name", "").strip(),
        "email": form.get("email", "").strip().lower(),
    }
    password = form.get("password", "")
    confirm = form.get("confirm_password", "")
    errors = {}
    if not 1 <= len(values["first_name"]) <= 50:
        errors["first_name"] = "Enter your first name (up to 50 characters)."
    if not 1 <= len(values["last_name"]) <= 50:
        errors["last_name"] = "Enter your last name (up to 50 characters)."
    if not EMAIL_RE.fullmatch(values["email"]) or len(values["email"]) > 254:
        errors["email"] = "Enter a valid email address, like name@example.com."
    if not 8 <= len(password) <= 128:
        errors["password"] = "Password must be 8 to 128 characters."
    elif confirm != password:
        errors["confirm_password"] = "Passwords don't match."
    return values, password, errors


@bp.route("/register", methods=("GET", "POST"))
def register():
    """ACC-1: a customer creates an account. New accounts are always customers."""
    if g.user is not None:
        return redirect(url_for("cars.search"))
    values, errors = {"first_name": "", "last_name": "", "email": ""}, {}
    if request.method == "POST":
        check_csrf()
        values, password, errors = validate_registration(request.form)
        if not errors:
            db = get_db()
            if db.execute("SELECT 1 FROM users WHERE email = ?", (values["email"],)).fetchone():
                errors["email"] = "An account already exists for this email. Log in instead."
            else:
                # ACC-1.3: passwords are stored only as salted hashes.
                db.execute(
                    "INSERT INTO users (first_name, last_name, email, password_hash, role)"
                    " VALUES (?, ?, ?, ?, 'customer')",
                    (values["first_name"], values["last_name"], values["email"],
                     generate_password_hash(password)),
                )
                db.commit()
                flash("Account created. Please log in.")
                return redirect(url_for("auth.login"))
    return render_template("auth/register.html", values=values, errors=errors), (400 if errors else 200)


@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("cars.search"))
