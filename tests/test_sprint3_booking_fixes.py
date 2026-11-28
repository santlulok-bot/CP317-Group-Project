import re
import sqlite3
from html import unescape

import pytest

from conftest import count_reservations, get_csrf
from driveeasy import booking as booking_module
from driveeasy.db import get_db

DATES = {'pickup': '2026-11-10', 'return': '2026-11-13'}
REVIEW = '/book/5?pickup=2026-11-10&return=2026-11-13'


def saved_row(app):
    with app.app_context():
        return get_db().execute('SELECT * FROM reservations ORDER BY id DESC').fetchone()


@pytest.mark.parametrize('price', ['NaN', 'inf', '-inf', '1e309', '1e100', '92233720368547760'])
def test_bad_price_filter_shows_error_instead_of_crashing(client, price):
    response = client.get('/search', query_string={**DATES, 'max_price': price})
    assert response.status_code == 200
    assert b'Max price' in response.data
    assert b'role="alert"' in response.data


def test_post_booking_uses_form_dates_not_query_string(app, client, login):
    login()
    token = get_csrf(client, REVIEW)
    response = client.post('/book/5?pickup=2026-11-20&return=2026-11-22',
                           data={**DATES, 'csrf_token': token})
    assert '/book/confirmation/' in response.headers['Location']
    row = saved_row(app)
    assert (row['start_date'], row['end_date'], row['days']) == ('2026-11-10', '2026-11-13', 3)


def test_cancelled_booking_view_uses_saved_status_and_original_total(app, client, login):
    login()
    token = get_csrf(client, REVIEW)
    response = client.post('/book/5', data={**DATES, 'csrf_token': token})
    code = response.headers['Location'].rsplit('/', 1)[-1]
    original_total = saved_row(app)['total_cents']
    token = get_csrf(client, f'/my-bookings/{code}/cancel')
    client.post(f'/my-bookings/{code}/cancel', data={'csrf_token': token})
    history = client.get('/my-bookings?tab=past').get_data(as_text=True)
    assert f'/book/confirmation/{code}' in history
    html = client.get(f'/book/confirmation/{code}').get_data(as_text=True)
    assert 'Booking cancelled' in html and 'Original total' in html
    assert 'Booking confirmed!' not in html
    assert '<div class="check"' not in html
    assert 'tab=past' in html
    row = saved_row(app)
    assert row['status'] == 'cancelled' and row['total_cents'] == original_total


def test_nondefault_tax_label_and_saved_quote_agree(app, client, login):
    app.config['TAX_RATE'] = 0.05
    login()
    html = client.get(REVIEW).get_data(as_text=True)
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match is not None
    token = match.group(1)
    assert 'HST (5%)' in html and 'HST (13%)' not in html
    response = client.post('/book/5', data={**DATES, 'csrf_token': token})
    row = saved_row(app)
    subtotal = 4500 * 3
    tax = round(subtotal * app.config['TAX_RATE'])
    assert (row['subtotal_cents'], row['tax_cents'], row['total_cents']) == (subtotal, tax, subtotal + tax)
    assert f'${(subtotal + tax) / 100:.2f}' in client.get(response.headers['Location']).get_data(as_text=True)


def test_changed_price_requires_review_before_confirming(app, client, login):
    login()
    token = get_csrf(client, REVIEW)
    with app.app_context():
        db = get_db()
        db.execute('UPDATE cars SET price_per_day_cents=5000 WHERE id=5')
        db.commit()
    response = client.post('/book/5', data={**DATES, 'csrf_token': token}, follow_redirects=True)
    html = response.get_data(as_text=True)
    assert 'The rental price changed' in html and '$169.50' in html
    assert count_reservations(app) == 0
    response = client.post('/book/5', data={**DATES, 'csrf_token': token})
    assert '/book/confirmation/' in response.headers['Location']
    assert saved_row(app)['total_cents'] == 5000 * 3 + round(5000 * 3 * 0.13)


def test_price_is_refreshed_after_transaction_lock(app, client, login, monkeypatch):
    login()
    token = get_csrf(client, REVIEW)
    original = booking_module.get_car_or_404

    def change_rate_after_read(car_id):
        old_car = original(car_id)
        connection = sqlite3.connect(app.config['DATABASE'])
        connection.execute('UPDATE cars SET price_per_day_cents=5000 WHERE id=?', (car_id,))
        connection.commit()
        connection.close()
        return old_car

    monkeypatch.setattr(booking_module, 'get_car_or_404', change_rate_after_read)
    response = client.post('/book/5', data={**DATES, 'csrf_token': token})
    assert response.status_code == 302 and '/book/5?' in response.headers['Location']
    assert count_reservations(app) == 0


def test_browser_money_fields_cannot_override_server_quote(app, client, login):
    login()
    token = get_csrf(client, REVIEW)
    client.post('/book/5', data={**DATES, 'csrf_token': token,
                               'total_cents': '1', 'tax_cents': '0', 'price_per_day_cents': '1'})
    row = saved_row(app)
    assert row['subtotal_cents'] == 4500 * 3
    assert row['total_cents'] == 4500 * 3 + round(4500 * 3 * 0.13)


@pytest.mark.parametrize('pickup,end,allowed', [
    ('2026-11-01', '2026-11-04', False),
    ('2026-11-02', '2026-11-04', False),
    ('2026-11-03', '2026-11-05', True),
])
def test_cancel_link_matches_pickup_policy(client, login, add_reservation, pickup, end, allowed):
    add_reservation(5, pickup, end, code='POLICY')
    login()
    html = client.get('/my-bookings').get_data(as_text=True)
    assert ('/my-bookings/POLICY/cancel' in html) is allowed


def test_unavailable_details_do_not_claim_another_booking(client):
    html = unescape(client.get('/cars/4', query_string=DATES).get_data(as_text=True))
    assert "This car can't be booked right now" in html
    assert 'This car is already booked for those dates' not in html
