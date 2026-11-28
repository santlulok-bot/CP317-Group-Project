"""REP-2 Vehicle Demand Report: booked rentals by inclusive pick-up dates."""
from datetime import date
import re

import pytest

from driveeasy.db import get_db
from driveeasy.reports import demand_summary

URL = "/staff/reports/demand"
RANGE = "?from=2026-10-01&to=2026-10-31"


@pytest.fixture
def manager(login):
    login("manager@example.com", "manager1234")


@pytest.fixture
def october(add_reservation):
    """Five SUV, three Sedan and one Luxury booking across actual fleet cars."""
    for n, car in enumerate((1, 2, 3, 1, 2, 5, 6, 5, 9), 1):
        add_reservation(car, f"2026-10-{n:02d}", f"2026-10-{n + 1:02d}", code=f"DEMAND-{n}")


def table_rows(html):
    match = re.search(r'<table[^>]*id="demand-table".*?</table>', html, re.S)
    assert match, "demand report should include the ranked table"
    table = match.group(0)
    return [[re.sub(r"<[^>]+>|\s+", " ", cell).strip()
             for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            for row in re.findall(r"<tr>(.*?)</tr>", table, re.S)[1:]]


def test_ranked_counts_and_rounded_shares(client, manager, october):
    response = client.get(URL + RANGE)
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert re.search(r'id="total-rentals">9<', html)
    assert re.search(r'id="total-types">3<', html)
    assert table_rows(html) == [
        ["1", "SUV", "5", "55.6%"],
        ["2", "Sedan", "3", "33.3%"],
        ["3", "Luxury", "1", "11.1%"],
    ]


def test_chart_uses_same_ranked_counts_and_accessible_labels(client, manager, october):
    html = client.get(URL + RANGE).get_data(as_text=True)
    assert 'aria-labelledby="demand-chart-title"' in html
    bars = re.findall(r'<meter id="demand-bar-(\d+)" min="0" max="(\d+)" value="(\d+)"', html)
    assert bars == [("1", "5", "5"), ("2", "5", "3"), ("3", "5", "1")]
    for rank, car_type, count, share in table_rows(html):
        assert f'<label for="demand-bar-{rank}">{car_type}: {count} rental' in html
        assert f"({share})</label>" in html
    assert "<script" not in html


def test_single_rental_is_not_hidden_by_preference_threshold(client, manager, add_reservation):
    add_reservation(9, "2026-10-12", "2026-10-13")
    html = client.get(URL + RANGE).get_data(as_text=True)
    assert table_rows(html) == [["1", "Luxury", "1", "100.0%"]]
    assert 'max="1" value="1"' in html
    assert "hidden for privacy" not in html


def test_cancelled_bookings_do_not_affect_counts(client, manager, add_reservation):
    add_reservation(1, "2026-10-12", "2026-10-13")
    add_reservation(7, "2026-10-12", "2026-10-13", status="cancelled", code="CANCELLED-DEMAND")
    html = client.get(URL + RANGE).get_data(as_text=True)
    assert table_rows(html) == [["1", "SUV", "1", "100.0%"]]
    assert re.search(r'id="total-rentals">1<', html)
    assert "Compact" not in html and "CANCELLED-DEMAND" not in html


def test_range_is_inclusive_and_counts_pickups_not_occupancy(client, manager, add_reservation):
    add_reservation(1, "2026-10-01", "2026-10-03", code="START-BOUNDARY")
    add_reservation(5, "2026-10-31", "2026-11-10", code="END-BOUNDARY")
    add_reservation(7, "2026-09-30", "2026-10-02", code="OVERLAPS-START")
    add_reservation(8, "2026-11-01", "2026-11-02", code="AFTER-END")
    html = client.get(URL + RANGE).get_data(as_text=True)
    assert table_rows(html) == [["1", "SUV", "1", "50.0%"], ["2", "Sedan", "1", "50.0%"]]
    assert re.search(r'id="total-rentals">2<', html)
    assert "both dates inclusive" in html
    assert "each booking counted once regardless of rental length" in html
    assert "not vehicle occupancy, revenue or unfulfilled demand" in html


def test_same_day_range_is_valid(client, manager, add_reservation):
    add_reservation(5, "2026-10-12", "2026-10-15")
    response = client.get(URL + "?from=2026-10-12&to=2026-10-12")
    assert response.status_code == 200
    assert table_rows(response.get_data(as_text=True)) == [["1", "Sedan", "1", "100.0%"]]


def test_empty_range_has_zero_totals_and_no_chart(client, manager):
    response = client.get(URL + RANGE)
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "No rentals in this date range" in html
    assert re.search(r'id="total-rentals">0<', html)
    assert re.search(r'id="total-types">0<', html)
    assert 'id="demand-table"' not in html and "<meter" not in html


def test_defaults_to_last_90_days_including_today(client, manager, add_reservation):
    add_reservation(1, "2026-08-05", "2026-08-06")
    add_reservation(5, "2026-11-02", "2026-11-03")
    add_reservation(7, "2026-08-04", "2026-08-06")
    add_reservation(8, "2026-11-03", "2026-11-04")
    html = client.get(URL).get_data(as_text=True)
    assert 'value="2026-08-05"' in html and 'value="2026-11-02"' in html
    assert re.search(r'id="total-rentals">2<', html)
    assert [row[1] for row in table_rows(html)] == ["SUV", "Sedan"]


@pytest.mark.parametrize("query,message", [
    ("?from=bad&to=2026-10-31", "From date must be a valid date"),
    ("?from=2026-10-01&to=bad", "To date must be a valid date"),
    ("?from=2026-02-30&to=2026-10-31", "From date must be a valid date"),
    ("?from=2026-10-31&to=2026-10-01", "must be on or after"),
    ("?from=2025-11-01&to=2026-11-02", "at most 366 days"),
])
def test_invalid_ranges_return_400_without_figures(client, manager, query, message):
    response = client.get(URL + query)
    assert response.status_code == 400
    html = response.get_data(as_text=True)
    assert message in html and 'role="alert"' in html
    assert 'id="total-rentals"' not in html and "<meter" not in html


def test_exactly_366_days_is_valid(client, manager):
    assert client.get(URL + "?from=2025-11-02&to=2026-11-02").status_code == 200


def test_guest_is_redirected_to_login(client):
    response = client.get(URL + RANGE)
    assert response.status_code == 302
    assert "/auth/login?next=" in response.headers["Location"]
    assert "Vehicle Demand Report" not in response.get_data(as_text=True)


@pytest.mark.parametrize("email,password", [
    ("staff@example.com", "staff1234"),
    ("alex@example.com", "demo1234"),
])
def test_non_manager_accounts_are_denied(client, login, email, password):
    login(email, password)
    assert client.get(URL + RANGE).status_code == 403
    assert client.get(URL + "?from=bad").status_code == 403


def test_tied_counts_have_deterministic_alphabetical_ranks(client, manager, add_reservation):
    for car in (5, 1, 9):
        add_reservation(car, "2026-10-12", "2026-10-13")
    expected = [["1", "Luxury", "1", "33.3%"], ["2", "SUV", "1", "33.3%"], ["3", "Sedan", "1", "33.3%"]]
    assert table_rows(client.get(URL + RANGE).get_data(as_text=True)) == expected
    assert table_rows(client.get(URL + RANGE).get_data(as_text=True)) == expected


def test_no_customer_details_vehicle_identifiers_or_booking_codes(app, client, manager, add_user, add_reservation):
    cancelled_user = add_user("cancelled-person@example.com")
    with app.app_context():
        db = get_db()
        db.execute("UPDATE users SET first_name = ?, last_name = ?, phone = ?, licence_number = ? WHERE id = ?",
                   ("CancelledPerson", "CancelledSurname", "519-555-9911", "PRIVATE-LICENCE", cancelled_user))
        db.commit()
    add_reservation(5, "2026-10-12", "2026-10-13", code="PRIVATE-BOOKING")
    add_reservation(7, "2026-10-12", "2026-10-13", status="cancelled", user_id=cancelled_user, code="CANCELLED-BOOKING")
    html = client.get(URL + RANGE).get_data(as_text=True)
    for detail in ("Alex", "Chen", "alex@example.com", "CancelledPerson", "CancelledSurname",
                   "cancelled-person@example.com", "519-555-9911", "PRIVATE-LICENCE",
                   "PRIVATE-BOOKING", "CANCELLED-BOOKING", "Honda", "Civic", "DRV-201"):
        assert detail not in html


def test_summary_contains_only_fleet_aggregates(app, october):
    with app.app_context():
        summary = demand_summary(date(2026, 10, 1), date(2026, 10, 31))
    assert set(summary) == {"total", "types", "top_type", "max_rentals"}
    assert summary["total"] == 9 and summary["top_type"] == "SUV" and summary["max_rentals"] == 5
    assert all(set(row) == {"label", "rentals", "share"} for row in summary["types"])


def test_reports_index_links_to_demand(client, manager):
    html = client.get("/staff/reports/").get_data(as_text=True)
    assert 'href="/staff/reports/demand"' in html
    assert "Vehicle Demand Report" in html
