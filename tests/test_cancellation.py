"""UI-3 tests against the real DriveEasy app, not a mock implementation."""
from datetime import date

import pytest
from werkzeug.security import generate_password_hash

from driveeasy import create_app
from driveeasy.db import get_db, init_db
from driveeasy.rental import RentalDates, is_car_available, price_quote

CODE = 'DE-90101'
TOKEN = 'test-cancellation-csrf-token'


@pytest.fixture
def cancel_app(tmp_path):
    app = create_app({
        'TESTING': True,
        'SECRET_KEY': 'isolated-cancellation-tests-only',
        'DATABASE': str(tmp_path / 'cancellation.sqlite'),
        'FIXED_TODAY': '2026-11-13',
    })
    with app.app_context():
        init_db(with_demo_data=True)
        db = get_db()
        db.execute(
            'INSERT INTO users (first_name,last_name,email,password_hash,role) '
            "VALUES (?,?,?,?, 'customer')",
            ('Other', 'Customer', 'other@example.com', generate_password_hash('other-test-password')),
        )
        db.commit()
        _add_reservation(app, CODE)
    yield app


def _add_reservation(app, code, start='2026-11-20', end='2026-11-23', status='confirmed'):
    db = get_db()
    uid = db.execute("SELECT id FROM users WHERE email='alex@example.com'").fetchone()['id']
    car = db.execute('SELECT * FROM cars WHERE id=1').fetchone()
    dates = RentalDates(date.fromisoformat(start), date.fromisoformat(end))
    quote = price_quote(car, dates)
    db.execute(
        'INSERT INTO reservations (booking_code,user_id,car_id,start_date,end_date,days,'
        'subtotal_cents,tax_cents,total_cents,status) VALUES (?,?,?,?,?,?,?,?,?,?)',
        (code, uid, car['id'], start, end, quote.days, quote.subtotal_cents,
         quote.tax_cents, quote.total_cents, status),
    )
    db.commit()


def _client(app, email='alex@example.com'):
    client = app.test_client()
    with app.app_context():
        uid = get_db().execute('SELECT id FROM users WHERE email=?', (email,)).fetchone()['id']
    with client.session_transaction() as session:
        session['user_id'] = uid
        session['csrf_token'] = TOKEN
    return client


def _row(app, code=CODE):
    with app.app_context():
        return dict(get_db().execute('SELECT * FROM reservations WHERE booking_code=?', (code,)).fetchone())


def test_review_is_read_only_and_contains_confirmation(cancel_app):
    response = _client(cancel_app).get(f'/my-bookings/{CODE}/cancel')
    assert response.status_code == 200
    assert b'Confirm cancellation' in response.data
    assert CODE.encode() in response.data
    assert _row(cancel_app)['status'] == 'confirmed'


def test_csrf_protected_post_cancels_but_preserves_history(cancel_app):
    client = _client(cancel_app)
    original = _row(cancel_app)
    response = client.post(f'/my-bookings/{CODE}/cancel', data={'csrf_token': TOKEN})
    assert response.status_code == 303
    assert response.headers['Location'].endswith('/my-bookings?tab=past')
    updated = _row(cancel_app)
    assert updated['status'] == 'cancelled'
    assert {k: v for k, v in updated.items() if k != 'status'} == {
        k: v for k, v in original.items() if k != 'status'
    }


def test_cancellation_frees_car_using_existing_availability_rule(cancel_app):
    dates = RentalDates(date(2026, 11, 20), date(2026, 11, 23))
    with cancel_app.app_context():
        assert not is_car_available(1, dates)
    _client(cancel_app).post(f'/my-bookings/{CODE}/cancel', data={'csrf_token': TOKEN})
    with cancel_app.app_context():
        assert is_car_available(1, dates)


@pytest.mark.parametrize('method', ['get', 'post'])
def test_guest_cannot_review_or_cancel(cancel_app, method):
    response = getattr(cancel_app.test_client(), method)(f'/my-bookings/{CODE}/cancel')
    assert response.status_code == 302
    assert '/auth/login' in response.headers['Location']
    assert _row(cancel_app)['status'] == 'confirmed'


@pytest.mark.parametrize('method', ['get', 'post'])
def test_other_customer_cannot_access_booking(cancel_app, method):
    client = _client(cancel_app, 'other@example.com')
    response = getattr(client, method)(f'/my-bookings/{CODE}/cancel', **(
        {'data': {'csrf_token': TOKEN}} if method == 'post' else {}
    ))
    assert response.status_code == 404
    assert _row(cancel_app)['status'] == 'confirmed'


@pytest.mark.parametrize('method', ['get', 'post'])
def test_staff_cannot_cancel_customer_booking_through_customer_endpoint(cancel_app, method):
    client = _client(cancel_app, 'staff@example.com')
    response = getattr(client, method)(f'/my-bookings/{CODE}/cancel', **(
        {'data': {'csrf_token': TOKEN}} if method == 'post' else {}
    ))
    assert response.status_code == 404
    assert _row(cancel_app)['status'] == 'confirmed'


@pytest.mark.parametrize('token', [None, '', 'wrong-token'])
def test_csrf_required_for_cancellation(cancel_app, token):
    response = _client(cancel_app).post(f'/my-bookings/{CODE}/cancel', data=(
        {} if token is None else {'csrf_token': token}
    ))
    assert response.status_code == 400
    assert _row(cancel_app)['status'] == 'confirmed'


def test_repeated_post_is_safe_and_does_not_delete_booking(cancel_app):
    client = _client(cancel_app)
    first = client.post(f'/my-bookings/{CODE}/cancel', data={'csrf_token': TOKEN})
    second = client.post(f'/my-bookings/{CODE}/cancel', data={'csrf_token': TOKEN})
    assert first.status_code == second.status_code == 303
    assert _row(cancel_app)['status'] == 'cancelled'


def test_already_cancelled_get_has_no_action_button(cancel_app):
    client = _client(cancel_app)
    client.post(f'/my-bookings/{CODE}/cancel', data={'csrf_token': TOKEN})
    response = client.get(f'/my-bookings/{CODE}/cancel')
    assert response.status_code == 200
    assert b'Booking already cancelled' in response.data
    assert b'Confirm cancellation' not in response.data


@pytest.mark.parametrize('start,end', [
    ('2026-11-13', '2026-11-16'),
    ('2026-11-11', '2026-11-14'),
    ('2026-11-08', '2026-11-10'),
])
def test_pickup_today_active_and_finished_rentals_cannot_be_cancelled(cancel_app, start, end):
    with cancel_app.app_context():
        db = get_db()
        db.execute('UPDATE reservations SET start_date=?,end_date=? WHERE booking_code=?', (start, end, CODE))
        db.commit()
    client = _client(cancel_app)
    review = client.get(f'/my-bookings/{CODE}/cancel')
    assert review.status_code == 200
    assert b'Confirm cancellation' not in review.data
    response = client.post(f'/my-bookings/{CODE}/cancel', data={'csrf_token': TOKEN})
    assert response.status_code == 409
    assert _row(cancel_app)['status'] == 'confirmed'


@pytest.mark.parametrize('method', ['get', 'post'])
def test_unknown_booking_returns_404(cancel_app, method):
    client = _client(cancel_app)
    response = getattr(client, method)('/my-bookings/DE-DOES-NOT-EXIST/cancel', **(
        {'data': {'csrf_token': TOKEN}} if method == 'post' else {}
    ))
    assert response.status_code == 404


def test_posted_user_id_does_not_override_session_owner(cancel_app):
    response = _client(cancel_app, 'other@example.com').post(
        f'/my-bookings/{CODE}/cancel', data={'csrf_token': TOKEN, 'user_id': '1'},
    )
    assert response.status_code == 404
    assert _row(cancel_app)['status'] == 'confirmed'


def test_cancelled_booking_moves_from_upcoming_to_past(cancel_app):
    client = _client(cancel_app)
    assert CODE.encode() in client.get('/my-bookings?tab=upcoming').data
    client.post(f'/my-bookings/{CODE}/cancel', data={'csrf_token': TOKEN})
    assert CODE.encode() not in client.get('/my-bookings?tab=upcoming').data
    assert CODE.encode() in client.get('/my-bookings?tab=past').data


def test_existing_booking_flow_can_reuse_cancelled_dates(cancel_app):
    client = _client(cancel_app)
    client.post(f'/my-bookings/{CODE}/cancel', data={'csrf_token': TOKEN})
    response = client.post('/book/1', data={
        'pickup': '2026-11-20', 'return': '2026-11-23', 'csrf_token': TOKEN,
    })
    assert response.status_code == 302
    assert '/book/confirmation/' in response.headers['Location']
    with cancel_app.app_context():
        rows = get_db().execute('SELECT * FROM reservations WHERE car_id=1').fetchall()
        assert len(rows) == 2
        assert sum(row['status'] == 'confirmed' for row in rows) == 1
        assert sum(row['status'] == 'cancelled' for row in rows) == 1
