"""ADMIN-1 Manage Cars - acceptance criteria tests.

Acceptance criteria (from the Sprint 1 backlog):
  Staff can add a car, edit its details and remove it; invalid input (missing fields,
  negative rate) is rejected; changes show in the car list right away.
"""
from conftest import get_csrf

from driveeasy.db import get_db

GOOD_CAR = {"make": "Mazda", "model": "CX-5", "car_type": "SUV", "price": "70", "seats": "5",
            "plate": "drv-900", "transmission": "Automatic", "status": "available",
            "features": "Air conditioning"}


def staff_login(login):
    return login("staff@example.com", "staff1234")


def post_form(client, url, **overrides):
    data = {**GOOD_CAR, **overrides, "csrf_token": get_csrf(client, url)}
    return client.post(url, data=data)


def car_row(app, plate):
    with app.app_context():
        return get_db().execute("SELECT * FROM cars WHERE plate = ?", (plate,)).fetchone()


# --- access (staff only) ---------------------------------------------------

def test_guest_is_sent_to_login(client):
    resp = client.get("/staff/")
    assert resp.status_code == 302 and "/auth/login" in resp.headers["Location"]


def test_customer_cannot_open_staff_pages(client, login):
    login()  # alex is a customer
    for url in ("/staff/", "/staff/cars/new", "/staff/cars/1/edit", "/staff/cars/1/remove"):
        assert client.get(url).status_code == 403


def test_staff_land_on_manage_cars_after_login(client, login):
    resp = staff_login(login)
    assert resp.headers["Location"].endswith("/staff/")


# --- ADMIN-1.2 car list ----------------------------------------------------

def test_car_list_shows_fleet_with_counts(client, login):
    staff_login(login)
    html = client.get("/staff/").get_data(as_text=True)
    assert "Toyota RAV4" in html and "DRV-101" in html and "$72.00" in html
    assert "Ford Escape" in html          # unavailable cars still listed for staff
    assert ">9</strong>" in html          # 9 cars in fleet
    assert ">8</strong>" in html and ">1</strong>" in html   # 8 available, 1 unavailable


def test_car_list_search_and_status_filter(client, login):
    staff_login(login)
    html = client.get("/staff/?q=civic").get_data(as_text=True)
    assert "Honda Civic" in html and "Toyota RAV4" not in html
    html = client.get("/staff/?status=unavailable").get_data(as_text=True)
    assert "Ford Escape" in html and "Honda Civic" not in html


# --- ADMIN-1.3 add and edit ------------------------------------------------

def test_add_car_saves_and_shows_in_list_and_search(client, login, app):
    staff_login(login)
    resp = post_form(client, "/staff/cars/new")
    assert resp.status_code == 302
    car = car_row(app, "DRV-900")                      # plate stored in capitals
    assert (car["make"], car["model"], car["price_per_day_cents"]) == ("Mazda", "CX-5", 7000)
    staff_list = client.get("/staff/").get_data(as_text=True)
    assert "was added" in staff_list and "<strong>Mazda CX-5</strong>" in staff_list
    search = client.get("/search?pickup=2026-11-10&return=2026-11-13&type=SUV").get_data(as_text=True)
    assert "Mazda CX-5" in search


def test_add_car_missing_fields_rejected(client, login, app):
    staff_login(login)
    resp = post_form(client, "/staff/cars/new", make="", model="", plate="")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "Make is required." in html and "Model is required." in html and "Licence plate is required." in html
    with app.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM cars").fetchone()[0] == 9


def test_negative_or_zero_rate_rejected(client, login, app):
    staff_login(login)
    for bad in ("-20", "0"):
        html = post_form(client, "/staff/cars/new", price=bad).get_data(as_text=True)
        assert "Daily rate must be more than $0." in html
    assert car_row(app, "DRV-900") is None


def test_non_numeric_rate_and_bad_seats_rejected(client, login):
    staff_login(login)
    html = post_form(client, "/staff/cars/new", price="cheap", seats="40").get_data(as_text=True)
    assert "Daily rate must be a number" in html
    assert "Seats must be a whole number from 1 to 15." in html


def test_duplicate_plate_rejected(client, login):
    staff_login(login)
    html = post_form(client, "/staff/cars/new", plate="DRV-101").get_data(as_text=True)
    assert "Another car already has this licence plate." in html


def test_form_keeps_typed_values_after_error(client, login):
    staff_login(login)
    html = post_form(client, "/staff/cars/new", price="-5").get_data(as_text=True)
    assert 'value="Mazda"' in html and 'value="CX-5"' in html


def test_edit_car_updates_details(client, login, app):
    staff_login(login)
    resp = post_form(client, "/staff/cars/5/edit", make="Honda", model="Civic Hybrid",
                     car_type="Sedan", price="49.99", plate="DRV-201")
    assert resp.status_code == 302
    car = car_row(app, "DRV-201")
    assert car["model"] == "Civic Hybrid" and car["price_per_day_cents"] == 4999
    assert "Honda Civic Hybrid" in client.get("/staff/").get_data(as_text=True)


def test_edit_form_is_prefilled(client, login):
    staff_login(login)
    html = client.get("/staff/cars/1/edit").get_data(as_text=True)
    assert 'value="Toyota"' in html and 'value="RAV4"' in html and 'value="72.00"' in html


def test_edit_can_keep_its_own_plate_but_not_take_another(client, login):
    staff_login(login)
    assert post_form(client, "/staff/cars/5/edit", plate="DRV-201", car_type="Sedan").status_code == 302
    html = post_form(client, "/staff/cars/5/edit", plate="DRV-101", car_type="Sedan").get_data(as_text=True)
    assert "Another car already has this licence plate." in html


def test_marking_car_unavailable_hides_it_from_search(client, login):
    staff_login(login)
    post_form(client, "/staff/cars/5/edit", make="Honda", model="Civic", car_type="Sedan",
              price="45", plate="DRV-201", status="unavailable")
    search = client.get("/search?pickup=2026-11-10&return=2026-11-13&type=Sedan").get_data(as_text=True)
    assert "<h2>Honda Civic</h2>" not in search       # not among the results
    assert "<h2>Toyota Corolla</h2>" in search


# --- ADMIN-1.4 remove with confirmation ------------------------------------

def test_remove_asks_for_confirmation_first(client, login, app):
    staff_login(login)
    html = client.get("/staff/cars/7/remove").get_data(as_text=True)
    assert "Remove this car?" in html and "Yes, Remove Car" in html
    assert car_row(app, "DRV-301")["status"] == "available"   # nothing removed yet


def test_remove_after_confirming(client, login, app):
    staff_login(login)
    token = get_csrf(client, "/staff/cars/7/remove")
    resp = client.post("/staff/cars/7/remove", data={"csrf_token": token})
    assert resp.status_code == 302
    assert car_row(app, "DRV-301")["status"] == "removed"
    staff_list = client.get("/staff/").get_data(as_text=True)
    assert "was removed" in staff_list                       # success message
    assert "<strong>Kia Soul</strong>" not in staff_list     # gone from the table
    assert "<h2>Kia Soul</h2>" not in client.get("/search?pickup=2026-11-10&return=2026-11-13").get_data(as_text=True)
    assert client.get("/cars/7").status_code == 404          # UI-4.3: removed car shows not-found


def test_car_with_upcoming_booking_cannot_be_removed(client, login, add_reservation, app):
    add_reservation(car_id=7, start="2026-11-20", end="2026-11-22")
    staff_login(login)
    html = client.get("/staff/cars/7/remove").get_data(as_text=True)
    assert "upcoming booking" in html and "Yes, Remove Car" not in html
    token = get_csrf(client, "/staff/cars/1/remove")   # token from any staff form
    client.post("/staff/cars/7/remove", data={"csrf_token": token})
    assert car_row(app, "DRV-301")["status"] == "available"


def test_car_with_only_past_bookings_can_be_removed(client, login, add_reservation, app):
    add_reservation(car_id=7, start="2026-10-01", end="2026-10-03")
    staff_login(login)
    token = get_csrf(client, "/staff/cars/7/remove")
    client.post("/staff/cars/7/remove", data={"csrf_token": token})
    assert car_row(app, "DRV-301")["status"] == "removed"


def test_removed_car_cannot_be_edited(client, login):
    staff_login(login)
    token = get_csrf(client, "/staff/cars/7/remove")
    client.post("/staff/cars/7/remove", data={"csrf_token": token})
    assert client.get("/staff/cars/7/edit").status_code == 404


def test_staff_forms_reject_posts_without_csrf_token(client, login, app):
    staff_login(login)
    assert client.post("/staff/cars/new", data=GOOD_CAR).status_code == 400
    assert client.post("/staff/cars/7/remove").status_code == 400
    assert car_row(app, "DRV-900") is None


def test_unknown_car_returns_404(client, login):
    staff_login(login)
    assert client.get("/staff/cars/999/edit").status_code == 404
