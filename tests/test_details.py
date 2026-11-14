"""UI-4 View Car Details (Santiago).

Acceptance criteria:
  Selecting a search result opens that car's details page with make, model, type,
  daily rate and availability; a removed car shows a not-found message.
"""
from conftest import get_csrf


def details(client, car_id, **params):
    return client.get(f"/cars/{car_id}", query_string=params)


def test_details_page_shows_make_model_type_rate_and_availability(client):
    html = details(client, 8).get_data(as_text=True)
    assert "Chrysler Pacifica" in html
    assert "Minivan" in html
    assert "$89.00" in html
    assert ">Available<" in html
    assert "7 seats" in html


def test_details_page_lists_features(client):
    html = details(client, 9).get_data(as_text=True)
    assert "Leather seats" in html and "Navigation" in html


def test_search_result_opens_matching_details_page(client):
    html = client.get("/search", query_string={"pickup": "2026-11-10", "return": "2026-11-13",
                                               "type": "Luxury"}).get_data(as_text=True)
    assert "/cars/9?pickup=2026-11-10&amp;return=2026-11-13" in html
    page = details(client, 9, pickup="2026-11-10", **{"return": "2026-11-13"})
    assert page.status_code == 200
    assert "BMW 3 Series" in page.get_data(as_text=True)


def test_details_with_dates_shows_availability_for_those_dates(client):
    html = details(client, 9, pickup="2026-11-10", **{"return": "2026-11-13"}).get_data(as_text=True)
    assert "Available for your dates" in html
    assert "3 days" in html


def test_unavailable_car_says_so_and_cannot_be_booked(client):
    html = details(client, 4).get_data(as_text=True)          # Ford Escape is 'unavailable'
    assert "Ford Escape" in html
    assert "Not available" in html
    assert "Check availability" not in html
    assert "Book This Car" not in html
    assert "See other SUV cars" in html


def test_unknown_car_shows_not_found_message(client):
    resp = details(client, 999)
    assert resp.status_code == 404
    assert "Car not found" in resp.get_data(as_text=True)


def test_removed_car_shows_not_found_message(client, login):
    login("staff@example.com", "staff1234")
    token = get_csrf(client, "/staff/cars/7/remove")
    client.post("/staff/cars/7/remove", data={"csrf_token": token})
    client.get("/auth/logout")
    resp = details(client, 7)
    assert resp.status_code == 404
    assert "Car not found" in resp.get_data(as_text=True)


def test_bad_dates_on_details_page_show_an_error(client):
    html = details(client, 1, pickup="2026-11-13", **{"return": "2026-11-10"}).get_data(as_text=True)
    assert 'role="alert"' in html
    assert "Book This Car" not in html
