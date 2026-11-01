import re

import pytest

from driveeasy import create_app
from driveeasy.db import get_db, init_db

TODAY = "2026-11-02"  # all tests pretend today is Mon Nov 2, 2026


@pytest.fixture
def app(tmp_path):
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test",
        "DATABASE": str(tmp_path / "test.sqlite"),
        "FIXED_TODAY": TODAY,
    })
    with app.app_context():
        init_db(with_demo_data=True)   # 9 cars (1 unavailable) + customer alex@example.com
    return app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def login(client):
    def _login(email="alex@example.com", password="demo1234"):
        return client.post("/auth/login", data={"email": email, "password": password})
    return _login


@pytest.fixture
def add_user(app):
    from werkzeug.security import generate_password_hash

    def _add(email="sam@example.com", password="pass1234"):
        with app.app_context():
            db = get_db()
            cur = db.execute(
                "INSERT INTO users (first_name, last_name, email, password_hash) VALUES (?, ?, ?, ?)",
                ("Sam", "Lee", email, generate_password_hash(password)),
            )
            db.commit()
            return cur.lastrowid
    return _add


@pytest.fixture
def add_reservation(app):
    """Insert a reservation directly, to set up 'already booked' situations."""
    def _add(car_id, start, end, status="confirmed", user_id=1, code=None):
        with app.app_context():
            db = get_db()
            db.execute(
                "INSERT INTO reservations (booking_code, user_id, car_id, start_date, end_date,"
                " days, subtotal_cents, tax_cents, total_cents, status)"
                " VALUES (?, ?, ?, ?, ?, 1, 100, 13, 113, ?)",
                (code or f"TEST-{car_id}-{start}-{status}", user_id, car_id, start, end, status),
            )
            db.commit()
    return _add


def get_csrf(client, url):
    """Open a page and pull the hidden CSRF token out of its form."""
    html = client.get(url).get_data(as_text=True)
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, "booking page should include a CSRF token"
    return match.group(1)


def count_reservations(app):
    with app.app_context():
        return get_db().execute("SELECT COUNT(*) FROM reservations").fetchone()[0]
