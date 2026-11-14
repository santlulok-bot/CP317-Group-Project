"""ACC-1 Create Customer Account and ACC-4 Staff and Manager Sign-In (Zeeshan).

ACC-1: A customer can register with valid details; a duplicate email is rejected with a
message; passwords are stored hashed; the customer can sign in and sign out.
ACC-4: Staff and managers sign in on the same login page and land on the Staff Dashboard;
a customer account cannot open staff pages.
"""
from conftest import get_csrf
from driveeasy.db import get_db

GOOD = {"first_name": "Jordan", "last_name": "Kim", "email": "jordan@example.com",
        "password": "secret123", "confirm_password": "secret123"}


def register(client, **changes):
    data = {**GOOD, **changes, "csrf_token": get_csrf(client, "/auth/register")}
    return client.post("/auth/register", data=data)


def user_row(app, email):
    with app.app_context():
        return get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()


# ---- ACC-1 ----

def test_login_page_links_to_registration(client):
    assert "Create an account" in client.get("/auth/login").get_data(as_text=True)


def test_register_creates_customer_and_redirects_to_login(client, app):
    resp = register(client)
    assert resp.status_code == 302 and "/auth/login" in resp.headers["Location"]
    row = user_row(app, "jordan@example.com")
    assert row["role"] == "customer"
    assert row["first_name"] == "Jordan"


def test_password_is_stored_as_salted_hash(client, app):
    register(client)
    stored = user_row(app, "jordan@example.com")["password_hash"]
    assert stored != "secret123"
    assert stored.startswith(("scrypt:", "pbkdf2:"))


def test_email_is_normalised(client, app):
    register(client, email="  Jordan@Example.COM ")
    assert user_row(app, "jordan@example.com") is not None


def test_duplicate_email_is_rejected_with_message(client, app):
    register(client)
    resp = register(client, email="JORDAN@example.com")
    assert resp.status_code == 400
    assert "An account already exists for this email" in resp.get_data(as_text=True)
    with app.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM users WHERE email = ?",
                                ("jordan@example.com",)).fetchone()[0] == 1


def test_invalid_fields_show_errors_and_create_nothing(client, app):
    resp = register(client, first_name="", email="not-an-email", password="short",
                    confirm_password="short")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 400
    assert "Enter your first name" in html
    assert "Enter a valid email address" in html
    assert "Password must be 8 to 128 characters." in html
    assert user_row(app, "not-an-email") is None


def test_passwords_must_match(client):
    html = register(client, confirm_password="different1").get_data(as_text=True)
    assert "Passwords don&#39;t match." in html or "Passwords don't match." in html


def test_registration_needs_csrf_token(client):
    assert client.post("/auth/register", data=GOOD).status_code == 400


def test_new_customer_can_log_in_and_out(client, login):
    register(client)
    resp = login("jordan@example.com", "secret123")
    assert resp.status_code == 302 and "/search" in resp.headers["Location"]
    assert "Log out" in client.get("/search").get_data(as_text=True)
    client.get("/auth/logout")
    assert "Log in" in client.get("/search").get_data(as_text=True)


def test_wrong_password_gives_one_generic_message(client, login):
    for email, pw in (("alex@example.com", "wrongpass"), ("nobody@example.com", "demo1234")):
        html = login(email, pw).get_data(as_text=True)
        assert "Incorrect email or password." in html


# ---- ACC-4 ----

def test_staff_land_on_staff_dashboard(client, login):
    resp = login("staff@example.com", "staff1234")
    assert resp.headers["Location"].endswith("/staff/")


def test_manager_lands_on_staff_dashboard(client, login):
    resp = login("manager@example.com", "manager1234")
    assert resp.headers["Location"].endswith("/staff/")
    assert client.get("/staff/").status_code == 200


def test_customer_cannot_open_staff_pages(client, login):
    login()
    for url in ("/staff/", "/staff/cars/new", "/staff/cars/1/edit"):
        assert client.get(url).status_code == 403


def test_guest_is_sent_to_login_for_staff_pages(client):
    resp = client.get("/staff/")
    assert resp.status_code == 302 and "/auth/login" in resp.headers["Location"]


def test_registration_cannot_create_staff_accounts(client, app):
    register(client, role="staff")
    assert user_row(app, "jordan@example.com")["role"] == "customer"
