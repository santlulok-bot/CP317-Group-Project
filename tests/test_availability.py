"""ADMIN-2 Update Car Availability - acceptance criteria tests (Santiago).

Acceptance criteria (from the product backlog):
  * Staff can switch a car between Available and Unavailable
  * Unavailable cars do not appear in customer search
  * Staff see a warning if the car has upcoming bookings
"""
from conftest import get_csrf

from driveeasy.db import get_db

CIVIC = 5    # Honda Civic, DRV-201, available in the seed data
ESCAPE = 4   # Ford Escape, DRV-104, unavailable in the seed data
SEARCH = "/search?pickup=2026-11-10&return=2026-11-13&type=Sedan"


def staff_login(login):
    return login("staff@example.com", "staff1234")


def set_status(client, car_id, status, **extra):
    token = get_csrf(client, "/staff/")
    return client.post(f"/staff/cars/{car_id}/status",
                       data={"status": status, "csrf_token": token, **extra})


def status_of(app, car_id):
    with app.app_context():
        return get_db().execute("SELECT status FROM cars WHERE id = ?", (car_id,)).fetchone()[0]


# --- ADMIN-2.1 toggle on the car list -------------------------------------

def test_car_list_has_a_toggle_button_for_each_car(client, login):
    staff_login(login)
    html = client.get("/staff/").get_data(as_text=True)
    assert html.count("Mark Unavailable</button>") == 8   # 8 available cars
    assert html.count("Mark Available</button>") == 1     # Ford Escape


def test_mark_unavailable_hides_car_from_search(client, login, app):
    assert "Honda Civic" in client.get(SEARCH).get_data(as_text=True)
    staff_login(login)
    resp = set_status(client, CIVIC, "unavailable")
    assert resp.status_code == 302
    assert status_of(app, CIVIC) == "unavailable"
    assert "is now Unavailable" in client.get("/staff/").get_data(as_text=True)
    assert "Honda Civic" not in client.get(SEARCH).get_data(as_text=True)


def test_mark_available_puts_car_back_in_search(client, login, app):
    staff_login(login)
    set_status(client, ESCAPE, "available")
    assert status_of(app, ESCAPE) == "available"
    html = client.get("/search?pickup=2026-11-10&return=2026-11-13&type=SUV").get_data(as_text=True)
    assert "Ford Escape" in html


def test_unavailable_car_cannot_be_booked(client, login, app):
    staff_login(login)
    set_status(client, CIVIC, "unavailable")
    client.get("/auth/logout")
    login()   # customer
    html = client.get(f"/cars/{CIVIC}?pickup=2026-11-10&return=2026-11-13").get_data(as_text=True)
    assert "Not available" in html


def test_dashboard_counts_update_after_toggle(client, login):
    staff_login(login)
    set_status(client, CIVIC, "unavailable")
    html = client.get("/staff/").get_data(as_text=True)
    assert ">7</strong>" in html and ">2</strong>" in html   # 7 available, 2 unavailable


# --- ADMIN-2.3 warning for upcoming bookings ------------------------------

def test_warning_shown_when_car_has_upcoming_bookings(client, login, add_reservation, app):
    add_reservation(CIVIC, "2026-11-20", "2026-11-23", code="DE-50001")
    staff_login(login)
    resp = set_status(client, CIVIC, "unavailable")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "1 upcoming booking" in html and "DE-50001" in html and "Alex" in html
    assert status_of(app, CIVIC) == "available"       # nothing changed yet


def test_confirming_the_warning_saves_and_keeps_bookings(client, login, add_reservation, app):
    add_reservation(CIVIC, "2026-11-20", "2026-11-23", code="DE-50001")
    staff_login(login)
    set_status(client, CIVIC, "unavailable", confirm="yes")
    assert status_of(app, CIVIC) == "unavailable"
    with app.app_context():
        booking = get_db().execute(
            "SELECT status FROM reservations WHERE booking_code = 'DE-50001'").fetchone()
    assert booking["status"] == "confirmed"           # bookings are never auto-cancelled


def test_past_or_cancelled_bookings_do_not_trigger_warning(client, login, add_reservation, app):
    add_reservation(CIVIC, "2026-10-01", "2026-10-05")                       # in the past
    add_reservation(CIVIC, "2026-11-20", "2026-11-23", status="cancelled")   # cancelled
    staff_login(login)
    resp = set_status(client, CIVIC, "unavailable")
    assert resp.status_code == 302 and status_of(app, CIVIC) == "unavailable"


def test_car_list_shows_upcoming_booking_count(client, login, add_reservation):
    add_reservation(CIVIC, "2026-11-20", "2026-11-23", code="A")
    add_reservation(CIVIC, "2026-11-25", "2026-11-27", code="B")
    staff_login(login)
    assert "2 booked" in client.get("/staff/").get_data(as_text=True)


def test_edit_form_warns_when_booked_car_made_unavailable(client, login, add_reservation):
    add_reservation(CIVIC, "2026-11-20", "2026-11-23")
    staff_login(login)
    url = f"/staff/cars/{CIVIC}/edit"
    data = {"make": "Honda", "model": "Civic", "car_type": "Sedan", "seats": "5",
            "transmission": "Automatic", "price": "45", "plate": "DRV-201",
            "status": "unavailable", "features": "", "csrf_token": get_csrf(client, url)}
    client.post(url, data=data)
    assert "1 upcoming booking" in client.get("/staff/").get_data(as_text=True)


# --- access and safety ----------------------------------------------------

def test_customer_cannot_change_status(client, login, app):
    login()
    resp = client.post(f"/staff/cars/{CIVIC}/status", data={"status": "unavailable"})
    assert resp.status_code == 403
    assert status_of(app, CIVIC) == "available"


def test_status_change_needs_csrf_token(client, login, app):
    staff_login(login)
    resp = client.post(f"/staff/cars/{CIVIC}/status", data={"status": "unavailable"})
    assert resp.status_code == 400 and status_of(app, CIVIC) == "available"


def test_invalid_status_rejected(client, login, app):
    staff_login(login)
    resp = set_status(client, CIVIC, "removed")       # removing has its own confirm page
    assert resp.status_code == 400 and status_of(app, CIVIC) == "available"


def test_unknown_or_removed_car_returns_404(client, login):
    staff_login(login)
    assert set_status(client, 999, "unavailable").status_code == 404
