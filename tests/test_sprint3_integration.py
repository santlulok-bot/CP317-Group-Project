"""SYS-1.2 End-to-end integration tests (Aryan, Sprint 3).

Each test drives the real pages through the test client (forms, CSRF tokens,
redirects), across several modules on one build. IDs match the Sprint 3
Testing and Review table (IT-01 to IT-11; IT-12 is the full suite itself).
"""
import re

from conftest import get_csrf

from driveeasy.db import get_db

CIVIC = 5                       # Honda Civic, Sedan, available in the seed fleet
PICKUP, RETURN = "2026-11-10", "2026-11-13"
DATES = f"pickup={PICKUP}&return={RETURN}"
SEDAN_SEARCH = f"/search?{DATES}&type=Sedan"


def register_and_login(client, first="Jordan", last="Rivera", email="jordan@example.com", password="secret123"):
    token = get_csrf(client, "/auth/register")
    resp = client.post("/auth/register", data={
        "csrf_token": token, "first_name": first, "last_name": last,
        "email": email, "password": password, "confirm_password": password})
    assert resp.status_code == 302, "registration should succeed"
    resp = client.post("/auth/login", data={"email": email, "password": password})
    assert resp.status_code == 302


def book(client, car_id=CIVIC, dates=DATES):
    token = get_csrf(client, f"/book/{car_id}?{dates}")
    pickup, return_ = re.findall(r"=(\d{4}-\d{2}-\d{2})", dates)
    return client.post(f"/book/{car_id}", data={"pickup": pickup, "return": return_, "csrf_token": token})


def booking_code(resp):
    match = re.search(r"/book/confirmation/(DE-\d+)", resp.headers.get("Location", ""))
    assert match, "booking should redirect to its confirmation page"
    return match.group(1)


def as_role(client, email, password):
    client.get("/auth/logout")
    client.post("/auth/login", data={"email": email, "password": password})


def reservation(app, code):
    with app.app_context():
        return get_db().execute("SELECT * FROM reservations WHERE booking_code = ?", (code,)).fetchone()


# --- Customer flow ----------------------------------------------------------

def test_it01_register_search_details_book(app, client):
    """ACC-1 -> UI-1 -> UI-4 -> UI-2"""
    register_and_login(client)
    assert "Honda Civic" in client.get(SEDAN_SEARCH).get_data(as_text=True)
    details = client.get(f"/cars/{CIVIC}?{DATES}").get_data(as_text=True)
    assert "Honda Civic" in details and "Book" in details

    code = booking_code(book(client))
    page = client.get(f"/book/confirmation/{code}").get_data(as_text=True)
    assert code in page and "Honda Civic" in page

    row = reservation(app, code)
    assert row["status"] == "confirmed"
    assert (row["start_date"], row["end_date"], row["days"]) == (PICKUP, RETURN, 3)
    assert row["total_cents"] == round(4500 * 3 * 1.13)


def test_it02_booked_car_disappears_from_search(client):
    """UI-2 -> UI-1"""
    register_and_login(client)
    book(client)
    html = client.get(SEDAN_SEARCH).get_data(as_text=True)
    assert "Honda Civic" not in html
    assert "Toyota Corolla" in html           # the other sedan is still free


def test_it03_second_overlapping_booking_is_rejected(app, client):
    """UI-2 double-booking guard across two customer accounts"""
    register_and_login(client)
    booking_code(book(client))
    other = app.test_client()
    register_and_login(other, "Casey", "Ng", "casey@example.com")
    overlap = "pickup=2026-11-11&return=2026-11-14"
    # Opening the booking page for taken dates sends the customer back to search...
    assert "/search?" in other.get(f"/book/{CIVIC}?{overlap}").headers["Location"]
    # ...and a form posted anyway (e.g. from a stale tab) is rejected by the re-check.
    token = get_csrf(other, f"/book/{CIVIC}?pickup=2026-11-20&return=2026-11-22")
    resp = other.post(f"/book/{CIVIC}", data={"pickup": "2026-11-11", "return": "2026-11-14", "csrf_token": token})
    assert "/search?" in resp.headers["Location"]
    with app.app_context():
        n = get_db().execute(
            "SELECT COUNT(*) FROM reservations WHERE car_id = ? AND status = 'confirmed'", (CIVIC,)).fetchone()[0]
    assert n == 1


def test_it04_cancel_from_my_bookings_frees_the_car(app, client):
    """UI-2 -> ACC-3 -> UI-3 -> UI-1"""
    register_and_login(client)
    code = booking_code(book(client))
    upcoming = client.get("/my-bookings").get_data(as_text=True)
    assert code in upcoming and f"/my-bookings/{code}/cancel" in upcoming

    token = get_csrf(client, f"/my-bookings/{code}/cancel")
    resp = client.post(f"/my-bookings/{code}/cancel", data={"csrf_token": token})
    assert resp.status_code == 303
    assert reservation(app, code)["status"] == "cancelled"
    assert code in client.get("/my-bookings?tab=past").get_data(as_text=True)   # kept in history
    assert "Honda Civic" in client.get(SEDAN_SEARCH).get_data(as_text=True)


def test_it05_profile_change_shows_in_manager_report(app, client):
    """ACC-2 -> UI-2 -> REP-1: one users table feeds every module"""
    register_and_login(client)
    token = get_csrf(client, "/auth/profile")
    resp = client.post("/auth/profile", data={
        "csrf_token": token, "first_name": "Jordy", "last_name": "Rivera",
        "email": "jordan@example.com", "phone": "519-555-0101", "licence_number": "", "current_password": ""})
    assert resp.status_code == 302
    book(client)
    as_role(client, "manager@example.com", "manager1234")
    html = client.get(f"/staff/reports/daily?date={PICKUP}").get_data(as_text=True)
    assert "Jordy R." in html


# --- Staff flow -------------------------------------------------------------

def test_it06_car_added_by_staff_appears_in_search(client, login):
    """ACC-4 -> ADMIN-1 -> UI-1"""
    login("staff@example.com", "staff1234")
    token = get_csrf(client, "/staff/cars/new")
    resp = client.post("/staff/cars/new", data={
        "csrf_token": token, "make": "Mazda", "model": "3", "car_type": "Sedan", "seats": "5",
        "transmission": "Automatic", "price": "47", "plate": "DRV-777", "status": "available", "features": ""})
    assert resp.status_code == 302
    client.get("/auth/logout")
    html = client.get(SEDAN_SEARCH).get_data(as_text=True)
    assert "Mazda 3" in html and "$47.00" in html


def test_it07_marking_booked_car_unavailable_warns_and_keeps_booking(app, client):
    """UI-2 -> ADMIN-2 -> UI-1"""
    register_and_login(client)
    code = booking_code(book(client))
    as_role(client, "staff@example.com", "staff1234")
    token = get_csrf(client, "/staff/")
    warn = client.post(f"/staff/cars/{CIVIC}/status", data={"status": "unavailable", "csrf_token": token})
    assert code in warn.get_data(as_text=True)
    client.post(f"/staff/cars/{CIVIC}/status", data={"status": "unavailable", "confirm": "yes", "csrf_token": token})
    assert reservation(app, code)["status"] == "confirmed"
    client.get("/staff/")                                          # shows (and clears) the flash message
    html = client.get("/search?pickup=2026-11-20&return=2026-11-22&type=Sedan").get_data(as_text=True)
    assert "Honda Civic" not in html


# --- Manager reports on real bookings -----------------------------------------

def test_it08_daily_summary_counts_real_bookings(client):
    """UI-2 + UI-3 -> REP-1: cancelled bookings are not counted"""
    register_and_login(client)
    book(client)                                                   # Civic picked up Nov 10
    cancelled = booking_code(book(client, 6))                      # Corolla, same dates
    token = get_csrf(client, f"/my-bookings/{cancelled}/cancel")
    client.post(f"/my-bookings/{cancelled}/cancel", data={"csrf_token": token})
    book(client, 1, "pickup=2026-11-07&return=2026-11-10")         # RAV4 returned Nov 10

    as_role(client, "manager@example.com", "manager1234")
    html = client.get(f"/staff/reports/daily?date={PICKUP}").get_data(as_text=True)
    assert re.search(r'id="total-pickups">1<', html)
    assert re.search(r'id="total-returns">1<', html)
    assert cancelled not in html


def test_it09_demand_counts_real_bookings_and_excludes_cancellations(app, client):
    """UI-2 -> REP-2 -> UI-3 -> REP-2: counts follow real booking status."""
    register_and_login(client)
    sedan = booking_code(book(client))
    suv = booking_code(book(client, 1))

    as_role(client, "manager@example.com", "manager1234")
    url = f"/staff/reports/demand?from={PICKUP}&to={PICKUP}"
    response = client.get(url)
    assert response.status_code == 200
    before = response.get_data(as_text=True)
    assert re.search(r'id="total-rentals">2<', before)
    assert re.search(r'<td>SUV</td>\s*<td class="num">1</td>', before)
    assert re.search(r'<td>Sedan</td>\s*<td class="num">1</td>', before)

    as_role(client, "jordan@example.com", "secret123")
    token = get_csrf(client, f"/my-bookings/{sedan}/cancel")
    cancelled = client.post(f"/my-bookings/{sedan}/cancel", data={"csrf_token": token})
    assert cancelled.status_code == 303
    assert reservation(app, sedan)["status"] == "cancelled"
    assert reservation(app, suv)["status"] == "confirmed"

    as_role(client, "manager@example.com", "manager1234")
    after = client.get(url).get_data(as_text=True)
    assert re.search(r'id="total-rentals">1<', after)
    assert re.search(r'<td>SUV</td>\s*<td class="num">1</td>', after)
    assert "Sedan" not in after and 'max="1" value="1"' in after
    for html in (before, after):
        for detail in ("Jordan", "Rivera", "jordan@example.com", sedan, suv):
            assert detail not in html


def test_it10_preference_report_uses_real_bookings(client):
    """UI-2 -> REP-3: rentals made through the booking page are grouped by type"""
    register_and_login(client)
    for car, dates in [(1, "pickup=2026-11-03&return=2026-11-05"), (2, "pickup=2026-11-03&return=2026-11-06"),
                       (3, "pickup=2026-11-04&return=2026-11-05")]:
        booking_code(book(client, car, dates))
    as_role(client, "manager@example.com", "manager1234")
    html = client.get("/staff/reports/preferences?from=2026-11-01&to=2026-11-30").get_data(as_text=True)
    assert re.search(r'id="total-rentals">3<', html)
    assert re.search(r'id="avg-days">2.0 days<', html)
    assert "jordan@example.com" not in html and "Rivera" not in html


# --- Role access across modules ----------------------------------------------

def test_it11_only_managers_see_and_open_reports(client, login):
    """ACC-4 -> SYS-1.1"""
    pages = ["/staff/reports/", "/staff/reports/daily", "/staff/reports/demand", "/staff/reports/preferences"]

    login("manager@example.com", "manager1234")
    dash = client.get("/staff/").get_data(as_text=True)
    assert 'href="/staff/reports/"' in dash
    assert all(client.get(p).status_code == 200 for p in pages)

    for email, password in [("staff@example.com", "staff1234"), ("alex@example.com", "demo1234")]:
        as_role(client, email, password)
        landing = "/staff/" if email.startswith("staff") else "/search"
        assert 'href="/staff/reports/"' not in client.get(landing).get_data(as_text=True)
        assert all(client.get(p).status_code == 403 for p in pages)


def test_reports_page_lists_all_built_reports(client, login):
    login("manager@example.com", "manager1234")
    html = client.get("/staff/reports/").get_data(as_text=True)
    assert 'href="/staff/reports/daily"' in html
    assert 'href="/staff/reports/demand"' in html
    assert 'href="/staff/reports/preferences"' in html
    assert "Vehicle Demand Report" in html
