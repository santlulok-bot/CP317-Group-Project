"""REP-1 Daily Rental Summary - acceptance criteria tests (Santiago, Sprint 3).

Acceptance criteria (from the product backlog):
  * Manager can pick a date and see cars picked up and returned that day
  * Totals for pick-ups and returns are shown
  * Only manager accounts can open the report
"""
import re

import pytest

URL = "/staff/reports/daily"


def manager(login):
    return login("manager@example.com", "manager1234")


def total(html, which):
    match = re.search(rf'id="total-{which}">(\d+)<', html)
    assert match, f"page should show a {which} total"
    return int(match.group(1))


def test_shows_pickups_and_returns_for_chosen_day(client, login, add_reservation):
    add_reservation(5, "2026-11-10", "2026-11-13", code="DE-11111")   # Civic picked up on the 10th
    add_reservation(1, "2026-11-07", "2026-11-10", code="DE-22222")   # RAV4 returned on the 10th
    manager(login)
    html = client.get(f"{URL}?date=2026-11-10").get_data(as_text=True)
    assert "DE-11111" in html and "Honda Civic" in html
    assert "DE-22222" in html and "Toyota RAV4" in html
    assert total(html, "pickups") == 1
    assert total(html, "returns") == 1


def test_totals_count_every_booking_on_that_day(client, login, add_reservation):
    for car in (1, 2, 5):
        add_reservation(car, "2026-11-12", "2026-11-15")
    add_reservation(6, "2026-11-09", "2026-11-12")
    manager(login)
    html = client.get(f"{URL}?date=2026-11-12").get_data(as_text=True)
    assert total(html, "pickups") == 3
    assert total(html, "returns") == 1


def test_cancelled_bookings_are_not_counted(client, login, add_reservation):
    add_reservation(5, "2026-11-10", "2026-11-13", status="cancelled", code="DE-CANCEL")
    manager(login)
    html = client.get(f"{URL}?date=2026-11-10").get_data(as_text=True)
    assert "DE-CANCEL" not in html
    assert total(html, "pickups") == 0


def test_bookings_on_other_days_are_left_out(client, login, add_reservation):
    add_reservation(5, "2026-11-11", "2026-11-14", code="DE-OTHER")
    manager(login)
    html = client.get(f"{URL}?date=2026-11-10").get_data(as_text=True)
    assert "DE-OTHER" not in html
    assert "No pick-ups on this day." in html
    assert "No returns on this day." in html


def test_defaults_to_today(client, login, add_reservation):
    add_reservation(5, "2026-11-02", "2026-11-04", code="DE-TODAY")   # conftest TODAY
    manager(login)
    html = client.get(URL).get_data(as_text=True)
    assert "DE-TODAY" in html
    assert 'value="2026-11-02"' in html


def test_customer_shown_by_first_name_and_initial_only(client, login, add_reservation):
    add_reservation(5, "2026-11-10", "2026-11-13")   # user 1 = Alex Chen
    manager(login)
    html = client.get(f"{URL}?date=2026-11-10").get_data(as_text=True)
    assert "Alex C." in html
    assert "Chen" not in html
    assert "alex@example.com" not in html


def test_invalid_date_shows_an_error(client, login):
    manager(login)
    resp = client.get(f"{URL}?date=not-a-date")
    assert resp.status_code == 400
    assert "Date must be a valid date" in resp.get_data(as_text=True)


@pytest.mark.parametrize("email,password", [
    ("staff@example.com", "staff1234"),
    ("alex@example.com", "demo1234"),
])
def test_only_managers_can_open_the_report(client, login, email, password):
    login(email, password)
    assert client.get(URL).status_code == 403


def test_blocked_staff_see_managers_only_message(client, login):
    login("staff@example.com", "staff1234")
    html = client.get(URL).get_data(as_text=True)
    assert "Managers only" in html
    assert "only for DriveEasy staff and managers" not in html
    assert 'href="/staff/"' in html                       # way back to Manage Cars


def test_guest_is_sent_to_login(client):
    resp = client.get(URL)
    assert resp.status_code == 302
    assert "/auth/login" in resp.headers["Location"]
