"""UI-1 Search Cars - acceptance criteria tests.

Demo cars: 1 RAV4 SUV $72, 2 CR-V SUV $68, 3 Sportage SUV $61, 4 Escape SUV (unavailable),
5 Civic Sedan $45, 6 Corolla Sedan $43, 7 Soul Compact $39, 8 Pacifica Minivan $89, 9 BMW Luxury $129.
"""

def search(client, **params):
    params.setdefault("pickup", "2026-11-10")
    params.setdefault("return", "2026-11-13")
    return client.get("/search", query_string=params).get_data(as_text=True)


def test_search_page_loads_with_form_and_car_types(client):
    html = client.get("/search").get_data(as_text=True)
    assert "Pick-up date" in html and "Return date" in html
    for t in ("SUV", "Sedan", "Compact", "Minivan", "Luxury"):
        assert f'<option value="{t}"' in html


def test_search_by_dates_lists_all_available_cars(client):
    html = search(client)
    assert "8 cars available" in html          # 9 cars minus the unavailable Escape
    assert "Toyota RAV4" in html


def test_search_by_type_shows_only_that_type(client):
    html = search(client, type="Sedan")
    assert "2 cars available" in html
    assert "Honda Civic" in html and "Toyota Corolla" in html
    assert "RAV4" not in html


def test_search_by_max_price(client):
    html = search(client, max_price="45")
    assert "Honda Civic" in html and "Kia Soul" in html
    assert "RAV4" not in html and "BMW" not in html


def test_results_sorted_cheapest_first(client):
    html = search(client, type="SUV")
    assert html.index("Kia Sportage") < html.index("Honda CR-V") < html.index("Toyota RAV4")


def test_unavailable_cars_never_shown(client):
    assert "Ford Escape" not in search(client, type="SUV")


def test_car_booked_for_overlapping_dates_is_hidden(client, add_reservation):
    add_reservation(car_id=5, start="2026-11-12", end="2026-11-15")   # Civic overlaps Nov 10-13
    html = search(client, type="Sedan")
    assert "Honda Civic" not in html
    assert "Toyota Corolla" in html


def test_car_returned_on_pickup_day_is_shown(client, add_reservation):
    add_reservation(car_id=5, start="2026-11-07", end="2026-11-10")   # returned the morning of Nov 10
    assert "Honda Civic" in search(client, type="Sedan")


def test_cancelled_booking_does_not_block_car(client, add_reservation):
    add_reservation(car_id=5, start="2026-11-10", end="2026-11-13", status="cancelled")
    assert "Honda Civic" in search(client, type="Sedan")


def test_no_matches_shows_clear_message(client):
    html = search(client, type="Luxury", max_price="50")
    assert "No cars available" in html


def test_return_before_pickup_is_rejected(client):
    html = search(client, pickup="2026-11-13", **{"return": "2026-11-10"})
    assert "Return date must be after the pick-up date." in html
    assert "cars available" not in html


def test_pickup_in_past_is_rejected(client):
    html = search(client, pickup="2026-10-01", **{"return": "2026-10-05"})
    assert "Pick-up date can&#39;t be in the past." in html


def test_rental_longer_than_30_days_is_rejected(client):
    html = search(client, pickup="2026-11-10", **{"return": "2026-12-20"})
    assert "at most 30 days" in html


def test_missing_return_date_is_rejected(client):
    html = client.get("/search", query_string={"pickup": "2026-11-10"}).get_data(as_text=True)
    assert "Choose both a pick-up date and a return date." in html


def test_bad_price_is_rejected(client):
    assert "Max price must be a number." in search(client, max_price="cheap")


def test_unknown_car_type_is_rejected(client):
    assert "Choose a car type from the list." in search(client, type="Spaceship")


def test_results_link_to_car_details_with_dates(client):
    html = search(client, type="Compact")
    assert "/cars/7?pickup=2026-11-10&amp;return=2026-11-13" in html


def test_car_details_page_shows_price_and_book_button(client):
    html = client.get("/cars/1?pickup=2026-11-10&return=2026-11-13").get_data(as_text=True)
    assert "Toyota RAV4" in html
    assert "$72.00" in html
    assert "3 days" in html
    assert "Book This Car" in html


def test_car_details_for_booked_dates_has_no_book_button(client, add_reservation):
    add_reservation(car_id=1, start="2026-11-11", end="2026-11-12")
    html = client.get("/cars/1?pickup=2026-11-10&return=2026-11-13").get_data(as_text=True)
    assert "Book This Car" not in html
    assert "already booked" in html


def test_missing_car_returns_404(client):
    assert client.get("/cars/999").status_code == 404


def test_search_input_is_escaped(client):
    html = client.get("/search", query_string={"type": "<script>x</script>", "pickup": "2026-11-10",
                                               "return": "2026-11-13"}).get_data(as_text=True)
    assert "<script>x</script>" not in html
