"""ACC-2 profile regression tests, using an isolated database per test.

These fixtures intentionally do not depend on or replace shared conftest fixtures.
"""

import re

import pytest
from flask import g, request_finished
from werkzeug.security import generate_password_hash

from driveeasy import create_app
from driveeasy.db import get_db


PASSWORD = "profile-test-password"
CSRF_TOKEN = "profile-test-csrf-token"
STORED_LICENCE = "PRIVATE-123456789"
OTHER_LICENCE = "OTHER-987654321"


@pytest.fixture
def profile_app(tmp_path):
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "profile-tests-only-not-a-production-secret",
        "DATABASE": str(tmp_path / "profile.sqlite"),
    })
    with app.app_context():
        db = get_db()
        db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                first_name TEXT NOT NULL,
                last_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                phone TEXT,
                licence_number TEXT,
                role TEXT NOT NULL DEFAULT 'customer'
                    CHECK (role IN ('customer', 'staff', 'manager')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        """)
        db.executemany(
            "INSERT INTO users (id, first_name, last_name, email, password_hash, "
            "phone, licence_number, role, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (1, "Ada", "Lovelace", "ada@example.com", generate_password_hash(PASSWORD),
                 "+1 519-555-0100", STORED_LICENCE, "customer", "2026-01-01 12:00:00"),
                (2, "Grace", "Hopper", "Grace@Example.com", generate_password_hash("other-secret"),
                 "+1 519-555-0101", OTHER_LICENCE, "staff", "2026-01-02 12:00:00"),
            ],
        )
        db.commit()
    return app


@pytest.fixture
def profile_client(profile_app):
    client = profile_app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
        session["csrf_token"] = CSRF_TOKEN
    return client


@pytest.fixture
def profile_form():
    return {
        "csrf_token": CSRF_TOKEN,
        "first_name": "Ada",
        "last_name": "Lovelace",
        "email": "ada@example.com",
        "phone": "+1 519-555-0100",
        "licence_number": "",
        "current_password": "",
    }


def _row(app, user_id=1):
    with app.app_context():
        return dict(get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())


def _snapshot(app):
    with app.app_context():
        return [dict(row) for row in get_db().execute("SELECT * FROM users ORDER BY id")]


def _post(client, form, **changes):
    return client.post("/auth/profile", data={**form, **changes})


def _assert_private(response):
    directives = {part.strip() for part in response.headers.get("Cache-Control", "").split(",")}
    assert {"private", "no-store"} <= directives


def _licence_input(response):
    match = re.search(r'<input\b[^>]*\bname="licence_number"[^>]*>', response.get_data(as_text=True))
    assert match is not None
    return match.group(0)


@pytest.mark.parametrize("method", ["get", "post"])
def test_guest_redirects_to_login_privately(profile_app, method):
    response = getattr(profile_app.test_client(), method)("/auth/profile")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]
    _assert_private(response)


def test_profile_get_is_private_and_only_shows_own_details(profile_client):
    response = profile_client.get("/auth/profile?user_id=2")
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    _assert_private(response)
    assert 'value="Ada"' in body
    assert 'value="Lovelace"' in body
    assert 'value="ada@example.com"' in body
    assert 'value="+1 519-555-0100"' in body
    assert "Grace@Example.com" not in body
    assert OTHER_LICENCE not in body


def test_profile_masks_licence_and_never_prefills_sensitive_fields(profile_client):
    response = profile_client.get("/auth/profile")
    body = response.get_data(as_text=True)
    assert STORED_LICENCE not in body
    assert "••••••••" in body
    assert "value=" not in _licence_input(response)
    password_input = re.search(r'<input\b[^>]*\bname="current_password"[^>]*>', body)
    assert password_input is not None
    assert "value=" not in password_input.group(0)
    assert 'name="user_id"' not in body
    assert 'name="password_hash"' not in body
    assert 'name="role"' not in body


def test_csrf_hidden_field_uses_shared_session_token(profile_client):
    body = profile_client.get("/auth/profile").get_data(as_text=True)
    assert f'name="csrf_token" value="{CSRF_TOKEN}"' in body


@pytest.mark.parametrize("token", [None, "incorrect-token", ""])
def test_missing_or_invalid_csrf_does_not_write(profile_client, profile_app, profile_form, token):
    before = _snapshot(profile_app)
    data = {**profile_form, "first_name": "Changed"}
    if token is None:
        data.pop("csrf_token")
    else:
        data["csrf_token"] = token
    response = profile_client.post("/auth/profile", data=data)
    assert response.status_code in (400, 403)
    _assert_private(response)
    assert _snapshot(profile_app) == before


def test_csrf_is_checked_before_password_or_field_validation(profile_client, profile_app, profile_form, monkeypatch):
    from driveeasy import profile as profile_module

    def unexpected_password_check(*args):
        pytest.fail("Password validation must not run before CSRF validation")

    monkeypatch.setattr(profile_module, "check_password_hash", unexpected_password_check)
    before = _snapshot(profile_app)
    response = _post(
        profile_client, profile_form, csrf_token="invalid", first_name="123",
        email="changed@example.com", current_password="wrong-secret",
    )
    assert response.status_code in (400, 403)
    _assert_private(response)
    assert _snapshot(profile_app) == before


@pytest.mark.parametrize("field", ["first_name", "last_name"])
@pytest.mark.parametrize("name", ["", "123", "A" * 81, "---", "Ada\n", "Ada\t", "A\x00da", "A\u200bda"])
def test_invalid_names_roll_back_all_fields(profile_client, profile_app, profile_form, field, name):
    before = _snapshot(profile_app)
    response = _post(profile_client, profile_form, **{field: name, "phone": "+44 20 7946 0958"})
    assert response.status_code == 400
    _assert_private(response)
    assert _snapshot(profile_app) == before


@pytest.mark.parametrize("first,last", [
    ("Élodie", "O’Neill"),
    ("Jean-Luc", "D'Arcy"),
    ("李", "王"),
    ("Jose\u0301", "de la Cruz"),
    ("Anne Marie", "Smith‑Jones"),
    ("A", "B" * 80),
])
def test_legitimate_unicode_names_are_accepted(profile_client, profile_app, profile_form, first, last):
    response = _post(profile_client, profile_form, first_name=first, last_name=last)
    assert response.status_code == 302
    assert _row(profile_app)["first_name"] == first
    assert _row(profile_app)["last_name"] == last


@pytest.mark.parametrize("phone", [
    "123456", "1234567890123456", "call me", "+1+5195550100", "5195550100 ext 2", "5195550100\n",
])
def test_invalid_phone_does_not_persist(profile_client, profile_app, profile_form, phone):
    before = _snapshot(profile_app)
    response = _post(profile_client, profile_form, phone=phone, first_name="Changed")
    assert response.status_code == 400
    assert _snapshot(profile_app) == before


@pytest.mark.parametrize("phone", ["1234567", "+123456789012345", "+44 (20) 7946-0958", "519.555.0100", "", "   "])
def test_optional_and_international_phone_formats(profile_client, profile_app, profile_form, phone):
    response = _post(profile_client, profile_form, phone=phone)
    assert response.status_code == 302
    assert _row(profile_app)["phone"] == (phone.strip() or None)


@pytest.mark.parametrize("licence", ["AB", "A" * 41, "AB/123", "ABC!123", "---", "AB123\n"])
def test_licence_project_format_validation(profile_client, profile_app, profile_form, licence):
    before = _snapshot(profile_app)
    response = _post(profile_client, profile_form, licence_number=licence)
    assert response.status_code == 400
    assert _snapshot(profile_app) == before
    assert STORED_LICENCE not in response.get_data(as_text=True)
    assert "value=" not in _licence_input(response)


@pytest.mark.parametrize("licence", ["ABC", "AB-123 456", "A" * 40])
def test_licence_replacement_is_saved_but_not_rendered(profile_client, profile_app, profile_form, licence):
    response = _post(profile_client, profile_form, licence_number=licence)
    assert response.status_code == 302
    _assert_private(response)
    assert _row(profile_app)["licence_number"] == licence
    body = profile_client.get(response.headers["Location"]).get_data(as_text=True)
    assert licence not in body
    assert STORED_LICENCE not in body


@pytest.mark.parametrize("licence", ["", "   "])
def test_blank_licence_preserves_stored_value(profile_client, profile_app, profile_form, licence):
    response = _post(profile_client, profile_form, licence_number=licence, first_name="Augusta")
    assert response.status_code == 302
    assert _row(profile_app)["licence_number"] == STORED_LICENCE


def test_omitted_licence_preserves_stored_value(profile_client, profile_app, profile_form):
    data = dict(profile_form)
    data.pop("licence_number")
    response = profile_client.post("/auth/profile", data=data)
    assert response.status_code == 302
    assert _row(profile_app)["licence_number"] == STORED_LICENCE


def test_explicit_clear_removes_licence(profile_client, profile_app, profile_form):
    response = _post(profile_client, profile_form, clear_licence="1")
    assert response.status_code == 302
    assert _row(profile_app)["licence_number"] is None
    body = profile_client.get("/auth/profile").get_data(as_text=True)
    assert "Not provided" in body
    assert STORED_LICENCE not in body


def test_clear_and_replacement_conflict_is_atomic(profile_client, profile_app, profile_form):
    before = _snapshot(profile_app)
    response = _post(profile_client, profile_form, clear_licence="1", licence_number="NEW-123", first_name="Changed")
    assert response.status_code == 400
    assert _snapshot(profile_app) == before
    assert "NEW-123" not in response.get_data(as_text=True)


@pytest.mark.parametrize("password", ["", "wrong-secret"])
def test_changed_email_requires_correct_password_and_rolls_back(profile_client, profile_app, profile_form, password):
    before = _snapshot(profile_app)
    response = _post(
        profile_client, profile_form, email="new@example.com", current_password=password,
        first_name="Changed", phone="1234567", licence_number="NEW-123456",
    )
    assert response.status_code == 400
    body = response.get_data(as_text=True)
    assert "correct current password" in body
    assert "NEW-123456" not in body
    assert STORED_LICENCE not in body
    if password:
        assert password not in body
    assert _snapshot(profile_app) == before


def test_changed_email_saves_normalized_address_with_password(profile_client, profile_app, profile_form):
    original = _row(profile_app)
    response = _post(
        profile_client, profile_form, email="  Augusta@Example.COM  ", current_password=PASSWORD,
    )
    assert response.status_code == 302
    assert _row(profile_app)["email"] == "augusta@example.com"
    assert _row(profile_app)["password_hash"] == original["password_hash"]
    assert PASSWORD not in response.get_data(as_text=True)


def test_current_email_case_change_needs_no_password(profile_client, profile_app, profile_form):
    response = _post(profile_client, profile_form, email="  ADA@EXAMPLE.COM  ", first_name="Augusta")
    assert response.status_code == 302
    assert _row(profile_app)["email"] == "ada@example.com"
    assert _row(profile_app)["first_name"] == "Augusta"


@pytest.mark.parametrize("email", [
    "", "not-an-email", "ada@example", "ada@@example.com", "ada @example.com", ".ada@example.com",
    "ada..name@example.com", "ada@-example.com", "ada@example.com\n", "a" * 65 + "@example.com",
    "a@" + "b" * 64 + ".com", "a" * 64 + "@" + ("b" * 63 + ".") * 3 + "com",
])
def test_invalid_email_is_rejected_atomically(profile_client, profile_app, profile_form, email):
    before = _snapshot(profile_app)
    response = _post(profile_client, profile_form, email=email, current_password=PASSWORD, first_name="Changed")
    assert response.status_code == 400
    assert _snapshot(profile_app) == before


def test_duplicate_email_check_is_case_insensitive_and_atomic(profile_client, profile_app, profile_form):
    before = _snapshot(profile_app)
    response = _post(
        profile_client, profile_form, email="  GRACE@EXAMPLE.COM ", current_password=PASSWORD,
        first_name="Changed", phone="1234567", licence_number="NEW-123456",
    )
    assert response.status_code == 400
    assert "email address is unavailable" in response.get_data(as_text=True)
    assert _snapshot(profile_app) == before


def test_integrity_error_rolls_back_all_fields(profile_client, profile_app, profile_form):
    # Force a real constraint failure after the UPDATE; no mocked rollback.
    with profile_app.app_context():
        db = get_db()
        db.executescript("""
            CREATE TRIGGER force_email_conflict AFTER UPDATE ON users
            WHEN NEW.email = 'race@example.com'
            BEGIN
                INSERT INTO users (first_name, last_name, email, password_hash)
                VALUES ('Race', 'Conflict', NEW.email, 'not-a-real-credential');
            END;
        """)
        db.commit()
    before = _snapshot(profile_app)
    response = _post(
        profile_client, profile_form, email="race@example.com", current_password=PASSWORD,
        first_name="Changed", phone="1234567", licence_number="NEW-123456",
    )
    assert response.status_code == 400
    _assert_private(response)
    assert "could not be saved" in response.get_data(as_text=True)
    assert _snapshot(profile_app) == before


def test_success_persists_own_fields_only_and_uses_prg(profile_client, profile_app, profile_form):
    original = _row(profile_app)
    other = _row(profile_app, 2)
    response = _post(
        profile_client, profile_form, first_name="  Augusta  ", last_name="King-Noel",
        email="  AUGUSTA@EXAMPLE.COM ", phone="+44 20 7946 0958",
        licence_number="UK-TEST 123", current_password=PASSWORD,
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/auth/profile")
    _assert_private(response)
    updated = _row(profile_app)
    for field, expected in {
        "first_name": "Augusta", "last_name": "King-Noel", "email": "augusta@example.com",
        "phone": "+44 20 7946 0958", "licence_number": "UK-TEST 123",
    }.items():
        assert updated[field] == expected
    for field in ("id", "role", "password_hash", "created_at"):
        assert updated[field] == original[field]
    assert _row(profile_app, 2) == other
    with profile_client.session_transaction() as session:
        assert ("success", "Profile updated successfully.") in session["_flashes"]
        assert session["user_id"] == 1
    response = profile_client.get(response.headers["Location"])
    assert response.status_code == 200
    _assert_private(response)
    assert "UK-TEST 123" not in response.get_data(as_text=True)


def test_posted_id_role_and_hash_are_ignored(profile_client, profile_app, profile_form):
    original = _row(profile_app)
    other = _row(profile_app, 2)
    response = _post(
        profile_client, profile_form, first_name="Augusta", user_id="2", id="2",
        role="manager", password_hash="attacker-supplied-hash",
    )
    assert response.status_code == 302
    updated = _row(profile_app)
    assert updated["first_name"] == "Augusta"
    assert updated["role"] == original["role"]
    assert updated["password_hash"] == original["password_hash"]
    assert _row(profile_app, 2) == other


def test_g_user_is_refreshed_after_update(profile_client, profile_app, profile_form):
    captured = []

    def on_finished(sender, response, **extra):
        captured.append(g.user["first_name"])

    with request_finished.connected_to(on_finished, profile_app):
        response = _post(profile_client, profile_form, first_name="Augusta")
    assert response.status_code == 302
    assert captured == ["Augusta"]


def test_errors_preserve_only_nonsensitive_input_and_escape_html(profile_client, profile_app, profile_form):
    before = _snapshot(profile_app)
    unsafe_name = '<script>alert("name")</script>'
    response = _post(
        profile_client, profile_form, first_name=unsafe_name, last_name="Changed",
        email="new@example.com", phone="1234567", licence_number="SECRET-LICENCE-INVALID!",
        current_password="wrong-secret",
    )
    assert response.status_code == 400
    _assert_private(response)
    body = response.get_data(as_text=True)
    assert unsafe_name not in body
    assert "&lt;script&gt;" in body
    assert 'value="Changed"' in body
    assert 'value="new@example.com"' in body
    assert 'value="1234567"' in body
    assert "SECRET-LICENCE-INVALID!" not in body
    assert "wrong-secret" not in body
    assert STORED_LICENCE not in body
    assert "value=" not in _licence_input(response)
    assert _snapshot(profile_app) == before


def test_sql_metacharacters_cannot_change_other_accounts(profile_client, profile_app, profile_form):
    before = _snapshot(profile_app)
    response = _post(profile_client, profile_form, email="x@example.com' OR 1=1 --", current_password=PASSWORD)
    assert response.status_code == 400
    assert _snapshot(profile_app) == before


@pytest.mark.parametrize("role", ["staff", "manager"])
def test_staff_roles_can_edit_only_their_own_profile(profile_client, profile_app, profile_form, role):
    with profile_app.app_context():
        db = get_db()
        db.execute("UPDATE users SET role = ? WHERE id = ?", (role, 1))
        db.commit()
    other = _row(profile_app, 2)
    response = _post(profile_client, profile_form, first_name="Augusta", user_id="2")
    assert response.status_code == 302
    assert _row(profile_app)["role"] == role
    assert _row(profile_app, 2) == other


def _change_from_another_connection_before_lock(profile_app, monkeypatch, changes):
    """Simulate another session committing after g.user was loaded, before lock.

    The mutation is a real separate SQLite connection, not a mocked user row.
    """
    import sqlite3
    from driveeasy import profile as profile_module

    original_get_db = profile_module.get_db
    changed = False

    def concurrent_update():
        nonlocal changed
        if not changed:
            changed = True
            with sqlite3.connect(profile_app.config['DATABASE']) as other:
                assignments = ', '.join(f'{field} = ?' for field in changes)
                other.execute(f'UPDATE users SET {assignments} WHERE id = 1', tuple(changes.values()))
        return original_get_db()

    monkeypatch.setattr(profile_module, 'get_db', concurrent_update)


def test_stale_form_cannot_undo_concurrent_email_change_without_password(
    profile_client, profile_app, profile_form, monkeypatch,
):
    _change_from_another_connection_before_lock(
        profile_app, monkeypatch, {'email': 'already-changed@example.com'},
    )
    response = _post(profile_client, profile_form, first_name='Augusta')
    assert response.status_code == 400
    assert 'correct current password' in response.get_data(as_text=True)
    assert _row(profile_app)['email'] == 'already-changed@example.com'
    assert _row(profile_app)['first_name'] == 'Ada'


def test_blank_licence_cannot_resurrect_concurrently_removed_value(
    profile_client, profile_app, profile_form, monkeypatch,
):
    _change_from_another_connection_before_lock(profile_app, monkeypatch, {'licence_number': None})
    response = _post(profile_client, profile_form, first_name='Augusta', licence_number='')
    assert response.status_code == 302
    assert _row(profile_app)['licence_number'] is None
    assert _row(profile_app)['first_name'] == 'Augusta'


def test_current_password_hash_is_reloaded_before_email_authorization(
    profile_client, profile_app, profile_form, monkeypatch,
):
    replacement_hash = generate_password_hash('new-current-password')
    _change_from_another_connection_before_lock(
        profile_app, monkeypatch, {'password_hash': replacement_hash},
    )
    response = _post(
        profile_client, profile_form, email='new@example.com', current_password=PASSWORD,
    )
    assert response.status_code == 400
    assert _row(profile_app)['email'] == 'ada@example.com'
    assert _row(profile_app)['password_hash'] == replacement_hash
