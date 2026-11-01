"""UI-2 Reserve a Car - acceptance criteria tests."""
from conftest import count_reservations, get_csrf

from driveeasy.db import get_db

BOOK_URL = "/book/1?pickup=2026-11-10&return=2026-11-13"   # Toyota RAV4, 3 days at $72


def book(client, url=BOOK_URL, car_id=1, pickup="2026-11-10", return_="2026-11-13"):
    token = get_csrf(client, url)
    return client.post(f"/book/{car_id}", data={"csrf_token": token, "pickup": pickup, "return": return_})


def test_guest_is_sent_to_login_before_booking(client):
    resp = client.get(BOOK_URL)
    assert resp.status_code == 302
    assert "/auth/login" in resp.headers["Location"]


def test_after_login_customer_returns_to_booking_page(client):
    resp = client.post("/auth/login", data={"email": "alex@example.com", "password": "demo1234",
                                            "next": BOOK_URL})
    assert resp.headers["Location"].endswith(BOOK_URL)


def test_login_does_not_redirect_to_other_sites(client):
    resp = client.post("/auth/login", data={"email": "alex@example.com", "password": "demo1234",
                                            "next": "//evil.example.com"})
    assert resp.headers["Location"].endswith("/search")


def test_booking_page_shows_price_breakdown(client, login):
    login()
    html = client.get(BOOK_URL).get_data(as_text=True)
    assert "3 days × $72.00" in html
    assert "$216.00" in html      # subtotal
    assert "$28.08" in html       # 13% HST
    assert "$244.08" in html      # total
    assert "Confirm Booking" in html


def test_booking_page_hides_full_licence_number(client, login):
    login()
    html = client.get(BOOK_URL).get_data(as_text=True)
    assert "•••• 4821" in html
    assert "C1234-56789-04821" not in html


def test_confirm_creates_reservation_and_shows_confirmation(client, login, app):
    login()
    resp = book(client)
    assert resp.status_code == 302
    assert "/book/confirmation/DE-" in resp.headers["Location"]

    with app.app_context():
        r = get_db().execute("SELECT * FROM reservations").fetchone()
    assert (r["car_id"], r["user_id"], r["status"]) == (1, 1, "confirmed")
    assert (r["start_date"], r["end_date"], r["days"]) == ("2026-11-10", "2026-11-13", 3)
    assert (r["subtotal_cents"], r["tax_cents"], r["total_cents"]) == (21600, 2808, 24408)

    html = client.get(resp.headers["Location"]).get_data(as_text=True)
    assert "Booking confirmed!" in html
    assert r["booking_code"] in html
    assert "Toyota RAV4" in html and "$244.08" in html


def test_booked_car_disappears_from_search(client, login):
    login()
    book(client)
    html = client.get("/search?pickup=2026-11-11&return=2026-11-12&type=SUV").get_data(as_text=True)
    assert "Toyota RAV4" not in html


def test_double_booking_is_prevented(client, login, add_reservation, app):
    login()
    token = get_csrf(client, BOOK_URL)          # customer opens the page while the car is free...
    add_reservation(car_id=1, start="2026-11-12", end="2026-11-14", user_id=1, code="OTHER")  # ...someone else books it
    resp = client.post("/book/1", data={"csrf_token": token, "pickup": "2026-11-10", "return": "2026-11-13"},
                       follow_redirects=True)
    assert "was just booked" in resp.get_data(as_text=True)
    assert count_reservations(app) == 1         # only the other booking exists


def test_booking_page_for_already_booked_car_redirects(client, login, add_reservation):
    login()
    add_reservation(car_id=1, start="2026-11-11", end="2026-11-12")
    resp = client.get(BOOK_URL, follow_redirects=True)
    assert "isn&#39;t available for those dates" in resp.get_data(as_text=True)


def test_unavailable_car_cannot_be_booked(client, login, app):
    login()
    resp = client.get("/book/4?pickup=2026-11-10&return=2026-11-13", follow_redirects=True)
    assert "isn&#39;t available" in resp.get_data(as_text=True)
    assert count_reservations(app) == 0


def test_invalid_dates_cannot_be_booked(client, login, app):
    login()
    resp = client.get("/book/1?pickup=2026-11-13&return=2026-11-10", follow_redirects=True)
    assert "Return date must be after the pick-up date." in resp.get_data(as_text=True)
    assert count_reservations(app) == 0


def test_post_without_csrf_token_is_rejected(client, login, app):
    login()
    resp = client.post("/book/1", data={"pickup": "2026-11-10", "return": "2026-11-13"})
    assert resp.status_code == 400
    assert count_reservations(app) == 0


def test_customer_cannot_see_someone_elses_confirmation(client, login, add_user):
    login()
    code = book(client).headers["Location"].rsplit("/", 1)[-1]
    client.get("/auth/logout")
    add_user()
    login("sam@example.com", "pass1234")
    assert client.get(f"/book/confirmation/{code}").status_code == 404


def test_booking_missing_car_returns_404(client, login):
    login()
    assert client.get("/book/999?pickup=2026-11-10&return=2026-11-13").status_code == 404


def test_wrong_password_shows_error(client):
    html = client.post("/auth/login", data={"email": "alex@example.com", "password": "nope"}).get_data(as_text=True)
    assert "Incorrect email or password." in html
