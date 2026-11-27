"""REP-3 Customer Preference Report - acceptance criteria tests (Aryan, Sprint 3).

Acceptance criteria (from the product backlog):
  * Report shows most popular car types and average rental length for a date range
  * All figures are grouped; no customer can be identified
  * Only manager accounts can open the report
"""
import re

import pytest

URL = "/staff/reports/preferences"
RANGE = "?from=2026-10-01&to=2026-10-31"
SUV, SEDAN, LUXURY = (1, 2, 3), (5, 6), 9   # car ids in the seed fleet


def manager(login):
    return login("manager@example.com", "manager1234")


def rows(html, table_id):
    table = re.search(rf'<table[^>]*id="{table_id}".*?</table>', html, re.S).group(0)
    out = []
    for tr in re.findall(r"<tr>(.*?)</tr>", table, re.S)[1:]:
        cells = [re.sub(r"<[^>]+>|\s+", " ", c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        out.append(cells)
    return out


@pytest.fixture
def october(add_reservation, add_user):
    """5 SUV rentals, 3 Sedan rentals, 1 Luxury rental in October 2026."""
    other = add_user("other@example.com")
    n = 0
    for car, start, end in [
        (1, "2026-10-01", "2026-10-03"), (2, "2026-10-05", "2026-10-09"), (3, "2026-10-10", "2026-10-12"),
        (1, "2026-10-14", "2026-10-21"), (2, "2026-10-20", "2026-10-22"),       # SUV: 2,4,2,7,2 days
        (5, "2026-10-02", "2026-10-05"), (6, "2026-10-08", "2026-10-11"), (5, "2026-10-15", "2026-10-18"),  # Sedan: 3,3,3
        (9, "2026-10-25", "2026-10-27"),                                         # Luxury: 1 rental
    ]:
        n += 1
        add_reservation(car, start, end, user_id=other if n % 2 else 1, code=f"OCT-{n}")


def set_days(app):
    """add_reservation stores days=1; fill in the real length like booking.py does."""
    from driveeasy.db import get_db
    with app.app_context():
        db = get_db()
        db.execute("UPDATE reservations SET days = julianday(end_date) - julianday(start_date)")
        db.commit()


def test_types_ranked_by_popularity(app, client, login, october):
    set_days(app)
    manager(login)
    html = client.get(URL + RANGE).get_data(as_text=True)
    types = rows(html, "types-table")
    assert [t[0] for t in types] == ["SUV", "Sedan", "Luxury"]
    assert types[0][1:] == ["5", "56%", "3.4 days"]      # 5 of 9, avg (2+4+2+7+2)/5
    assert types[1][1:] == ["3", "33%", "3.0 days"]


def test_totals_and_average_length(app, client, login, october):
    set_days(app)
    manager(login)
    html = client.get(URL + RANGE).get_data(as_text=True)
    assert re.search(r'id="total-rentals">9<', html)
    assert re.search(r'id="avg-days">3.1 days<', html)  # 28 days / 9 rentals
    assert "Most popular type" in html and "SUV" in html


def test_groups_smaller_than_three_are_hidden(app, client, login, october):
    set_days(app)
    manager(login)
    types = rows(client.get(URL + RANGE).get_data(as_text=True), "types-table")
    luxury = types[2]
    assert luxury[0] == "Luxury"
    assert "hidden for privacy" in luxury[1]
    assert "1" not in luxury[1]


def test_rental_length_buckets(app, client, login, october):
    set_days(app)
    manager(login)
    lengths = dict((r[0], r[1:]) for r in rows(client.get(URL + RANGE).get_data(as_text=True), "lengths-table"))
    assert lengths["1-2 days"] == ["4", "44%"]       # 2,2,2,2 (SUV x3 + Luxury)
    assert lengths["3-6 days"] == ["4", "44%"]       # 4,3,3,3
    assert "hidden" in lengths["7-13 days"][0]       # only one 7-day rental


def test_no_customer_details_in_report(app, client, login, october):
    set_days(app)
    manager(login)
    html = client.get(URL + RANGE).get_data(as_text=True)
    for detail in ("Alex", "Chen", "alex@example.com", "other@example.com", "OCT-1"):
        assert detail not in html.split("<main", 1)[1]


def test_cancelled_and_out_of_range_rentals_not_counted(app, client, login, add_reservation):
    for car in (1, 2, 3):
        add_reservation(car, "2026-10-05", "2026-10-07", code=f"IN-{car}")
    add_reservation(5, "2026-10-06", "2026-10-08", status="cancelled", code="CXL")
    add_reservation(6, "2026-09-20", "2026-09-22", code="SEPT")
    set_days(app)
    manager(login)
    html = client.get(URL + RANGE).get_data(as_text=True)
    assert re.search(r'id="total-rentals">3<', html)
    assert "Sedan" not in html.split('id="types-table"', 1)[1].split("</table>")[0]


def test_too_few_rentals_shows_no_figures(client, login, add_reservation):
    add_reservation(1, "2026-10-05", "2026-10-07")
    manager(login)
    html = client.get(URL + RANGE).get_data(as_text=True)
    assert "Not enough rentals to report" in html
    assert 'id="types-table"' not in html


def test_defaults_to_last_90_days(client, login):
    manager(login)
    html = client.get(URL).get_data(as_text=True)
    assert 'value="2026-08-05"' in html and 'value="2026-11-02"' in html


@pytest.mark.parametrize("query,message", [
    ("?from=2026-10-31&to=2026-10-01", "must be on or after"),
    ("?from=bad&to=2026-10-01", "From date must be a valid date"),
    ("?from=2025-01-01&to=2026-10-01", "at most 366 days"),
])
def test_invalid_ranges_show_errors(client, login, query, message):
    manager(login)
    resp = client.get(URL + query)
    assert resp.status_code == 400
    assert message in resp.get_data(as_text=True)


@pytest.mark.parametrize("email,password", [
    ("staff@example.com", "staff1234"),
    ("alex@example.com", "demo1234"),
])
def test_only_managers_can_open_the_report(client, login, email, password):
    login(email, password)
    assert client.get(URL).status_code == 403
