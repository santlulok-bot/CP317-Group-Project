"""UI-3 cancellation addition for the existing ACC-3 bookings blueprint.

Aryan's rental-history implementation remains unchanged.
"""
from flask import abort, flash, g, redirect, render_template, request, url_for

from .auth import login_required
from .bookings import bp
from .db import get_db
from .rental import today
from .security import check_csrf


@bp.route('/my-bookings/<code>/cancel', methods=('GET', 'POST'))
@login_required
def cancel(code):
    """Review a cancellation; only a CSRF-protected POST can change status.

    Policy: a rental can be cancelled before its pickup date, not after it
    has started. Dates are the shared rental.today() calendar dates.
    Repeated cancellation is safe and never deletes the rental history.
    """
    if request.method == 'POST':
        check_csrf()

    db = get_db()
    booking = db.execute(
        'SELECT r.*, c.make, c.model, c.car_type FROM reservations r '
        'JOIN cars c ON c.id = r.car_id '
        'WHERE r.booking_code = ? AND r.user_id = ?',
        (code, g.user['id']),
    ).fetchone()
    if booking is None:
        abort(404)

    now = today().isoformat()
    allowed = booking['status'] == 'confirmed' and booking['start_date'] > now

    if request.method == 'POST':
        if booking['status'] == 'cancelled':
            flash('This booking is already cancelled.')
            return redirect(url_for('bookings.my_bookings', tab='past'), code=303)
        if not allowed:
            return render_template(
                'bookings/cancel.html', booking=booking, can_cancel=False,
                error='A rental cannot be cancelled on or after its pickup date.',
            ), 409

        # The conditions are checked again in the UPDATE. This prevents a stale
        # confirmation form from changing another owner's or started rental.
        try:
            cursor = db.execute(
                "UPDATE reservations SET status = 'cancelled' "
                "WHERE booking_code = ? AND user_id = ? AND status = 'confirmed' "
                'AND start_date > ?',
                (code, g.user['id'], now),
            )
            db.commit()
        except Exception:
            db.rollback()
            raise

        if cursor.rowcount:
            flash('Booking cancelled. It remains in your rental history.')
        else:
            flash('This booking has already changed. Please check its current status.')
        return redirect(url_for('bookings.my_bookings', tab='past'), code=303)

    return render_template(
        'bookings/cancel.html', booking=booking, can_cancel=allowed, error=None,
    )
