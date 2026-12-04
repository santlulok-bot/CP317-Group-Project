"""Regression tests for the final code-freeze pass (Zeeshan)."""
import re

from conftest import TODAY, count_reservations, get_csrf

from driveeasy.db import get_db


def login_as(client, email, password):
    return client.post("/auth/login", data={"email": email, "password": password})


def hidden_value(html, name):
    match = re.search(rf'name="{name}" value="([^"]+)"', html)
    assert match, f"{name} should be in the page"
    return match.group(1)


# --- ADMIN-1 daily rate: no sub-cent price can reach the database ----------

def test_add_car_rejects_rate_that_rounds_to_zero(client):
    login_as(client, "staff@example.com", "staff1234")
    token = get_csrf(client, "/staff/cars/new")
    resp = client.post("/staff/cars/new", data={
        "csrf_token": token, "make": "Test", "model": "Cheap", "car_type": "Sedan",
        "seats": "5", "transmission": "Automatic", "price": "0.001",
        "plate": "ZZ-001", "status": "available", "features": "",
    })
    assert resp.status_code == 200
    assert b"at least $0.01" in resp.data
    with client.application.app_context():
        assert get_db().execute("SELECT 1 FROM cars WHERE plate = 'ZZ-001'").fetchone() is None


def test_add_car_accepts_one_cent_rate(client):
    login_as(client, "staff@example.com", "staff1234")
    token = get_csrf(client, "/staff/cars/new")
    resp = client.post("/staff/cars/new", data={
        "csrf_token": token, "make": "Test", "model": "Penny", "car_type": "Sedan",
        "seats": "5", "transmission": "Automatic", "price": "0.01",
        "plate": "ZZ-002", "status": "available", "features": "",
    }, follow_redirects=True)
    assert resp.status_code == 200
    with client.application.app_context():
        car = get_db().execute("SELECT price_per_day_cents FROM cars WHERE plate = 'ZZ-002'").fetchone()
    assert car["price_per_day_cents"] == 1


# --- UI-2 booking: a stale review form cannot book at a new price ----------

def test_stale_review_total_is_rejected_when_session_entry_is_gone(client):
    login_as(client, "alex@example.com", "demo1234")
    page = client.get("/book/1?pickup=2026-11-10&return=2026-11-13").get_data(as_text=True)
    old_total = hidden_value(page, "reviewed_total")

    with client.session_transaction() as sess:
        sess["booking_quotes"] = {}          # simulate the 8-entry cap evicting it

    with client.application.app_context():
        db = get_db()
        db.execute("UPDATE cars SET price_per_day_cents = price_per_day_cents + 5000 WHERE id = 1")
        db.commit()

    resp = client.post("/book/1", data={
        "csrf_token": hidden_value(page, "csrf_token"),
        "pickup": "2026-11-10", "return": "2026-11-13", "reviewed_total": old_total,
    })
    assert resp.status_code == 302
    assert "/book/1" in resp.headers["Location"]
    assert count_reservations(client.application) == 0


def test_review_form_total_matches_quote(client):
    login_as(client, "alex@example.com", "demo1234")
    page = client.get("/book/1?pickup=2026-11-10&return=2026-11-13").get_data(as_text=True)
    total = int(hidden_value(page, "reviewed_total"))
    assert total > 0
    assert f"${total / 100:,.2f}" in page


# --- ACC-2 privacy: very short licence numbers are never shown -------------

def test_short_licence_is_masked_completely(client):
    login_as(client, "alex@example.com", "demo1234")
    with client.application.app_context():
        db = get_db()
        db.execute("UPDATE users SET licence_number = 'ABC' WHERE id = 1")
        db.commit()
    page = client.get("/book/1?pickup=2026-11-10&return=2026-11-13").get_data(as_text=True)
    assert "ABC" not in page
    assert "••••" in page


# --- ACC-4 redirects stay on site even with odd characters -----------------

def test_login_rejects_control_character_redirect(client):
    resp = client.post("/auth/login?next=/%09/evil.example",
                       data={"email": "alex@example.com", "password": "demo1234"})
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/search"


def test_login_keeps_a_normal_local_redirect(client):
    resp = client.post("/auth/login?next=/book/1%3Fpickup%3D2026-11-10%26return%3D2026-11-13",
                       data={"email": "alex@example.com", "password": "demo1234"})
    assert resp.status_code == 302
    assert resp.headers["Location"].startswith("/book/1")


# --- Shared CSRF helper: a non-ASCII token is a form error, not a crash ----

def test_non_ascii_csrf_token_returns_400(client):
    client.get("/auth/register")
    resp = client.post("/auth/register", data={
        "csrf_token": "é", "first_name": "A", "last_name": "B",
        "email": "new@example.com", "password": "password123",
        "confirm_password": "password123",
    })
    assert resp.status_code == 400


# --- REP-1: calendar limits do not crash the report ------------------------

def test_daily_report_handles_calendar_limits(client):
    login_as(client, "manager@example.com", "manager1234")
    for day in ("0001-01-01", "9999-12-31"):
        resp = client.get(f"/staff/reports/daily?date={day}")
        assert resp.status_code == 200
        assert b"Previous day" not in resp.data or day != "0001-01-01"
        assert b"Next day" not in resp.data or day != "9999-12-31"
