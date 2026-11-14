"""ACC-2: authenticated account viewing, validation and profile editing."""

from functools import wraps
import re
import sqlite3
import unicodedata

from flask import abort, flash, g, make_response, redirect, render_template, request, url_for
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash

from .auth import bp, login_required
from .db import get_db
from .security import check_csrf


_NAME_PUNCTUATION = {" ", "'", "’", "ʼ", "-", "‐", "‑"}
_EMAIL_PATTERN = re.compile(
    r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+"
    r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?"
)
_PHONE_PATTERN = re.compile(r"\+?[0-9() .-]+")


def _private_response(view):
    """Include auth redirects and CSRF errors in the no-store boundary."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        try:
            response = make_response(view(*args, **kwargs))
        except HTTPException as error:
            response = error.get_response()
        response.headers["Cache-Control"] = "private, no-store"
        return response
    return wrapped


def _has_control(value):
    return any(unicodedata.category(character).startswith("C") for character in value)


def _valid_name(raw, value):
    return (
        1 <= len(value) <= 80
        and not _has_control(raw)
        and any(unicodedata.category(character).startswith("L") for character in value)
        and all(
            unicodedata.category(character)[0] in {"L", "M"}
            or character in _NAME_PUNCTUATION
            for character in value
        )
    )


def _valid_email(value):
    if len(value) > 254 or not _EMAIL_PATTERN.fullmatch(value):
        return False
    local, domain = value.rsplit("@", 1)
    return (
        len(local) <= 64
        and not local.startswith(".")
        and not local.endswith(".")
        and ".." not in local
        and all(len(label) <= 63 for label in domain.split("."))
    )


def _render_profile(values, errors=None, status=200):
    # Never pass submitted licence or password values back to the template.
    return render_template(
        "auth/profile.html",
        values=values,
        errors=errors or {},
        has_licence=bool(g.user["licence_number"]),
    ), status


@bp.route("/profile", methods=("GET", "POST"))
@_private_response
@login_required
def profile():
    """View or update only the account selected by the authenticated session."""
    if request.method == "POST":
        # Shared protection runs before reading/validating any submitted fields.
        if check_csrf() is False:
            abort(400, description="Invalid CSRF token.")

    values = {
        field: (g.user[field] or "")
        for field in ("first_name", "last_name", "email", "phone")
    }
    if request.method == "GET":
        return _render_profile(values)

    raw = {field: request.form.get(field, "") for field in values}
    values = {field: value.strip() for field, value in raw.items()}
    values["email"] = values["email"].lower()
    errors = {}

    for field, label in (("first_name", "First name"), ("last_name", "Last name")):
        if not _valid_name(raw[field], values[field]):
            errors[field] = f"{label} must contain 1–80 characters: letters, spaces, apostrophes or hyphens."

    if _has_control(raw["email"]) or not _valid_email(values["email"]):
        errors["email"] = "Enter a valid email address of at most 254 characters."

    phone = values["phone"]
    if _has_control(raw["phone"]) or (
        phone and (
            not _PHONE_PATTERN.fullmatch(phone)
            or not 7 <= sum(character in "0123456789" for character in phone) <= 15
        )
    ):
        errors["phone"] = "Use 7–15 digits, with an optional leading +, spaces, parentheses, dots or hyphens."

    raw_licence = request.form.get("licence_number", "")
    licence = raw_licence.strip()
    clear_licence = request.form.get("clear_licence") in {"1", "on"}
    if clear_licence and licence:
        errors["licence_number"] = "Choose either a replacement licence number or removal, not both."
    elif _has_control(raw_licence) or (
        licence and (
            not 3 <= len(licence) <= 40
            or not any(character.isalnum() for character in licence)
            or not all(character.isalnum() or character in " -" for character in licence)
        )
    ):
        errors["licence_number"] = "Use 3–40 letters, digits, spaces or hyphens (project format only)."

    if errors:
        return _render_profile(values, errors, 400)

    user_id = g.user["id"]
    db = get_db()
    try:
        with db:
            # Reload authorization-sensitive state after acquiring the lock.
            # Another session may have changed email/password or removed the
            # licence since auth.load_logged_in_user populated g.user.
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if current is None:
                abort(403)
            g.user = current
            if values["email"] != current["email"].strip().lower():
                current_password = request.form.get("current_password", "")
                if not current_password or not check_password_hash(current["password_hash"], current_password):
                    return _render_profile(
                        values, {"current_password": "Enter your correct current password to change your email."}, 400
                    )
            replacement_licence = (
                None if clear_licence else licence if licence else current["licence_number"]
            )
            # UNIQUE(email) is case-sensitive in the shared schema, so keep
            # this normalized duplicate check under the same write lock.
            duplicate = db.execute(
                "SELECT id FROM users WHERE LOWER(TRIM(email)) = ? AND id != ?",
                (values["email"], user_id),
            ).fetchone()
            if duplicate is not None:
                return _render_profile(
                    values, {"email": "That email address is unavailable."}, 400
                )
            db.execute(
                "UPDATE users SET first_name = ?, last_name = ?, email = ?, "
                "phone = ?, licence_number = ? WHERE id = ?",
                (
                    values["first_name"], values["last_name"], values["email"],
                    phone or None, replacement_licence, user_id,
                ),
            )
    except sqlite3.IntegrityError:
        # The connection context rolls back every field, including race failures.
        return _render_profile(
            values, {"email": "Your changes could not be saved. Check the email address and try again."}, 400
        )

    g.user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    flash("Profile updated successfully.", "success")
    return redirect(url_for("auth.profile"))
