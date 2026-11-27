"""DriveEasy - online car rental system (CP317A, Group 24).

Application factory. Each team member's feature lives in its own blueprint:

    auth.py     - register, log in / log out, roles (Zeeshan, ACC-1 / ACC-4)
    cars.py     - search cars (UI-1, Aryan) and car details (UI-4, Santiago)
    staff.py    - Manage Cars for staff        (Aryan, ADMIN-1)
    booking.py  - reserve a car, confirmation  (UI-2, Sprint 2 - built early)
    bookings.py - My Bookings / rental history (ACC-3, Aryan); cancel route (UI-3) goes here
    reports.py  - manager reports: Daily Rental Summary (REP-1, Santiago),
                  Customer Preference Report (REP-3, Aryan); REP-2 plugs in here (Sprint 3)
"""
import os
import secrets

from flask import Flask, current_app, render_template, session


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-me"),
        DATABASE=os.path.join(app.instance_path, "driveeasy.sqlite"),
        TAX_RATE=0.13,          # Ontario HST
        MAX_RENTAL_DAYS=30,
        FIXED_TODAY=None,       # tests set this so date checks are predictable
    )
    if test_config:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)

    from . import db
    db.init_app(app)

    from . import auth, booking, cars, staff, profile
    app.register_blueprint(auth.bp)
    app.register_blueprint(cars.bp)
    app.register_blueprint(booking.bp)
    app.register_blueprint(staff.bp)

    from . import bookings, cancellation                     # ACC-3 Rental History (Sprint 2)
    app.register_blueprint(bookings.bp)

    from . import reports                                    # REP-1 / REP-3 manager reports (Sprint 3)
    app.register_blueprint(reports.bp)

    register_template_helpers(app)
    register_error_pages(app)

    @app.route("/")
    def index():
        from flask import redirect, url_for
        return redirect(url_for("cars.search"))

    return app


def register_template_helpers(app):
    # Date formats that work on Windows, Mac and Linux (strftime's %-d doesn't on Windows).
    from datetime import date

    def as_date(d):
        return date.fromisoformat(d) if isinstance(d, str) else d

    app.add_template_filter(lambda d: f"{as_date(d):%b} {as_date(d).day}", "md")
    app.add_template_filter(lambda d: f"{as_date(d):%a, %b} {as_date(d).day}, {as_date(d).year}", "mdy_long")
    app.add_template_filter(lambda d: f"{as_date(d):%b} {as_date(d).day}, {as_date(d).year}", "mdy")

    @app.context_processor
    def helpers():
        def has_endpoint(name):
            """Nav links only show for pages that exist yet, so the layout
            never breaks while teammates are still building their features."""
            return name in current_app.view_functions

        def csrf_token():
            if "csrf_token" not in session:
                session["csrf_token"] = secrets.token_urlsafe(32)
            return session["csrf_token"]

        def money(cents):
            return f"${cents / 100:,.2f}"

        return {"has_endpoint": has_endpoint, "csrf_token": csrf_token, "money": money}


def register_error_pages(app):
    @app.errorhandler(404)
    def not_found(_e):
        return render_template("errors/404.html"), 404

    @app.errorhandler(403)
    def forbidden(_e):
        return render_template("errors/403.html"), 403
