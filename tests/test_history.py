"""ACC-3 View Rental History (My Bookings) - acceptance criteria tests.

Acceptance criteria (Milestone 02 backlog, ACC-3):
  1. Each history entry shows the car, rental dates, total price and booking status.
  2. Filtering by date range returns only matching rentals belonging to that customer.
  3. When there are no matching rentals, a clear message is shown instead of an empty list.
Tests pretend today is 2026-11-02 (see conftest.py).
"""
from conftest import get_csrf


def history(client, **params):
    return client.get("/my-bookings", query_string=params).get_data(as_text=True)


def seed(add_reservation, user_id=1):
    add_reservation(car_id=5, start="2026-09-01", end="2026-09-04", user_id=user_id, code=f"PAST-{user_id}")
    add_reservation(car_id=8, start="2026-10-10", end="2026-10-12", user_id=user_id, code=f"OCT-{user_id}")
    add_reservation(car_id=1, start="2026-10-20", end="2026-10-22", status="cancelled", user_id=user_id, code=f"CXL-{user_id}")
    add_reservation(car_id=6, start="2026-11-10", end="2026-11-13", user_id=user_id, code=f"NOV-{user_id}")
    add_reservation(car_id=9, start="2026-12-05", end="2026-12-07", user_id=user_id, code=f"DEC-{user_id}")


# --- access and privacy ----------------------------------------------------

def test_guest_is_sent_to_login(client):
    resp = client.get("/my-bookings")
    assert resp.status_code == 302 and "/auth/login" in resp.headers["Location"]


def test_customer_sees_only_their_own_bookings(client, login, add_reservation, add_user):
    other = add_user()
    seed(add_reservation, user_id=1)
    seed(add_reservation, user_id=other)
    login()
    html = history(client) + history(client, tab="past")
    assert "NOV-1" in html and "PAST-1" in html
    assert f"NOV-{other}" not in html and f"PAST-{other}" not in html


# --- AC1: entries show car, dates, total and status ------------------------

def test_upcoming_tab_shows_future_bookings_soonest_first(client, login, add_reservation):
    seed(add_reservation)
    login()
    html = history(client)
    assert "Toyota Corolla" in html and "BMW 3 Series" in html
    assert "Honda Civic" not in html                       # past booking not in upcoming
    assert html.index("NOV-1") < html.index("DEC-1")


def test_entry_shows_car_dates_total_and_status(client, login, add_reservation):
    seed(add_reservation)
    login()
    html = history(client)
    assert "Toyota Corolla" in html
    assert "Nov 10 – Nov 13, 2026" in html
    assert "$1.13" in html                                 # total from the reservation row
    assert "Confirmed" in html


def test_past_tab_shows_completed_and_cancelled_newest_first(client, login, add_reservation):
    seed(add_reservation)
    login()
    html = history(client, tab="past")
    assert "Completed" in html and "Cancelled" in html
    assert "Toyota Corolla" not in html                    # upcoming booking not in past
    assert html.index("CXL-1") < html.index("OCT-1") < html.index("PAST-1")


def test_tab_counts(client, login, add_reservation):
    seed(add_reservation)
    login()
    html = history(client)
    assert 'Upcoming <span class="count">2</span>' in html
    assert 'Past <span class="count">3</span>' in html


def test_total_spent_leaves_out_cancelled_bookings(client, login, add_reservation):
    seed(add_reservation)            # each test reservation totals $1.13
    login()
    html = history(client, tab="past")
    assert "Total spent" in html and "<strong>$2.26</strong>" in html   # 2 completed, 1 cancelled


def test_booking_made_in_the_app_appears_in_history(client, login):
    login()
    token = get_csrf(client, "/book/1?pickup=2026-11-20&return=2026-11-23")
    code = client.post("/book/1", data={"csrf_token": token, "pickup": "2026-11-20", "return": "2026-11-23"}
                       ).headers["Location"].rsplit("/", 1)[-1]
    html = history(client)
    assert code in html and "Toyota RAV4" in html and "$244.08" in html


def test_view_button_opens_booking_details(client, login, add_reservation):
    seed(add_reservation)
    login()
    assert 'href="/book/confirmation/NOV-1"' in history(client)


# --- AC2: date filter ------------------------------------------------------

def test_date_filter_returns_only_matching_rentals(client, login, add_reservation):
    seed(add_reservation)
    login()
    html = history(client, tab="past", **{"from": "2026-10-01", "to": "2026-10-31"})
    assert "OCT-1" in html and "CXL-1" in html
    assert "PAST-1" not in html
    assert "in these dates" in html


def test_date_filter_includes_rentals_that_overlap_the_range(client, login, add_reservation):
    seed(add_reservation)
    login()
    html = history(client, **{"from": "2026-11-12", "to": "2026-11-12"})   # mid-rental day
    assert "NOV-1" in html and "DEC-1" not in html


def test_only_from_or_only_to_works(client, login, add_reservation):
    seed(add_reservation)
    login()
    assert "DEC-1" in history(client, **{"from": "2026-12-01"}) and "NOV-1" not in history(client, **{"from": "2026-12-01"})
    assert "PAST-1" in history(client, tab="past", to="2026-09-30") and "OCT-1" not in history(client, tab="past", to="2026-09-30")


def test_to_before_from_shows_error(client, login, add_reservation):
    seed(add_reservation)
    login()
    html = history(client, **{"from": "2026-12-01", "to": "2026-11-01"})
    assert "The &#39;To&#39; date must be on or after the &#39;From&#39; date." in html
    assert "NOV-1" not in html


def test_invalid_date_shows_error(client, login):
    login()
    assert "From date must be a valid date." in history(client, **{"from": "yesterday"})


# --- AC3: clear message when nothing matches -------------------------------

def test_no_bookings_shows_message_not_empty_table(client, login):
    login()
    html = history(client)
    assert "No upcoming bookings" in html and "<table" not in html
    assert "No past bookings yet" in history(client, tab="past")


def test_no_matches_for_filter_shows_message(client, login, add_reservation):
    seed(add_reservation)
    login()
    html = history(client, tab="past", **{"from": "2025-01-01", "to": "2025-01-31"})
    assert "No bookings in these dates" in html and "<table" not in html


# --- integration with UI-2 and UI-3 ----------------------------------------

def test_confirmation_page_links_to_my_bookings(client, login):
    login()
    token = get_csrf(client, "/book/1?pickup=2026-11-20&return=2026-11-23")
    loc = client.post("/book/1", data={"csrf_token": token, "pickup": "2026-11-20", "return": "2026-11-23"}).headers["Location"]
    assert "View My Bookings" in client.get(loc).get_data(as_text=True)


def test_cancel_button_appears_when_ui3_route_exists(app, add_reservation):
    seed(add_reservation)
    # Reuse the real route when UI-3 is implemented; retain compatibility with
    # the original absent-route fixture without overwriting its endpoint.
    if "bookings.cancel" not in app.view_functions:
        app.add_url_rule("/my-bookings/<code>/cancel", endpoint="bookings.cancel", view_func=lambda code: "ok")
    c = app.test_client()
    c.post("/auth/login", data={"email": "alex@example.com", "password": "demo1234"})
    html = c.get("/my-bookings").get_data(as_text=True)
    assert 'href="/my-bookings/NOV-1/cancel"' in html
    assert "/cancel" not in c.get("/my-bookings?tab=past").get_data(as_text=True)


def test_no_cancel_button_before_ui3_exists(app, client, login, add_reservation, monkeypatch):
    # Keep testing the original has_endpoint absence behavior in this fixture.
    monkeypatch.delitem(app.view_functions, "bookings.cancel", raising=False)
    seed(add_reservation)
    login()
    assert "/cancel" not in history(client)


def test_unknown_tab_falls_back_to_upcoming(client, login, add_reservation):
    seed(add_reservation)
    login()
    assert "NOV-1" in history(client, tab="nonsense")
