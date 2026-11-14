"""Additional UI-2 integration evidence; existing booking.py is credited to Aryan."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from driveeasy import booking as booking_module
from driveeasy.db import get_db
from test_cancellation import TOKEN, _client, cancel_app  # shared isolated app fixture


@pytest.mark.parametrize('iteration', range(3))
def test_simultaneous_overlapping_bookings_commit_only_one(cancel_app, monkeypatch, iteration):
    """Two real request connections begin booking together; SQLite serializes writes.

    Synchronize before BEGIN IMMEDIATE, never inside the locked transaction.
    Each request has its own Flask client and request-scoped DB connection.
    """
    ready = Barrier(2, timeout=10)
    original_get_car = booking_module.get_car_or_404

    def synchronize_before_transaction(car_id):
        car = original_get_car(car_id)
        ready.wait()
        return car

    monkeypatch.setattr(booking_module, 'get_car_or_404', synchronize_before_transaction)
    customers = [_client(cancel_app), _client(cancel_app, 'other@example.com')]
    data = {'pickup': '2026-11-24', 'return': '2026-11-27', 'csrf_token': TOKEN}

    def submit(client):
        response = client.post('/book/1', data=data)
        return response.status_code, response.headers.get('Location', '')

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(submit, customers))

    assert all(status == 302 for status, _ in results)
    assert sum('/book/confirmation/' in target for _, target in results) == 1
    assert sum('/search?' in target for _, target in results) == 1
    with cancel_app.app_context():
        rows = get_db().execute(
            "SELECT * FROM reservations WHERE car_id=1 AND status='confirmed' "
            "AND start_date='2026-11-24' AND end_date='2026-11-27'",
        ).fetchall()
        assert len(rows) == 1


def test_existing_confirmation_remains_private_to_owner(cancel_app):
    owner_response = _client(cancel_app).get('/book/confirmation/DE-90101')
    other_response = _client(cancel_app, 'other@example.com').get('/book/confirmation/DE-90101')
    assert owner_response.status_code == 200
    assert b'DE-90101' in owner_response.data
    assert other_response.status_code == 404


def test_existing_price_summary_uses_persisted_database_quote(cancel_app):
    response = _client(cancel_app).get('/book/1?pickup=2026-11-24&return=2026-11-27')
    assert response.status_code == 200
    with cancel_app.app_context():
        from driveeasy.rental import parse_dates, price_quote
        car = get_db().execute('SELECT * FROM cars WHERE id=1').fetchone()
        dates, errors = parse_dates('2026-11-24', '2026-11-27')
        assert not errors
        quote = price_quote(car, dates)
    assert f'${quote.total_cents / 100:,.2f}'.encode() in response.data
