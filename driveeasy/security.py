"""Small security helpers shared by every feature."""
import secrets

from flask import abort, request, session


def check_csrf():
    """Reject form posts that didn't come from one of our own pages.

    Every form that changes data includes:
        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    """
    sent = request.form.get("csrf_token", "")
    expected = session.get("csrf_token", "")
    if not sent or not expected:
        abort(400, "Form expired. Please go back and try again.")
    try:
        matches = secrets.compare_digest(sent, expected)
    except TypeError:            # compare_digest needs ASCII-only strings
        matches = False
    if not matches:
        abort(400, "Form expired. Please go back and try again.")
