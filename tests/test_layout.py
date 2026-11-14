"""Shared layout and navigation."""


def test_home_redirects_to_search(client):
    resp = client.get("/")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/search")


def test_nav_shows_search_and_login_for_guests(client):
    html = client.get("/search").get_data(as_text=True)
    assert 'href="/search"' in html
    assert "Log in" in html
    assert "Log out" not in html


def test_nav_marks_current_page(client):
    import re
    html = client.get("/search").get_data(as_text=True)
    assert re.search(r'<a href="/search"\s+aria-current="page"', html)


def test_nav_shows_name_and_logout_when_logged_in(client, login):
    login()
    html = client.get("/search").get_data(as_text=True)
    assert "Hi, Alex" in html
    assert "Log out" in html


def test_nav_hides_links_to_pages_not_built_yet(app, client, monkeypatch):
    # Exercise the original absent-endpoint hook in an isolated fixture, even
    # now that Profile is implemented. The other routes remain unchanged.
    monkeypatch.delitem(app.view_functions, "auth.profile", raising=False)
    html = client.get("/search").get_data(as_text=True)
    assert "Profile" not in html


def test_nav_link_appears_when_teammate_page_is_added(app):
    from flask import url_for
    if "auth.profile" not in app.view_functions:
        app.add_url_rule("/profile", endpoint="auth.profile", view_func=lambda: "ok")
    with app.test_request_context():
        target = url_for("auth.profile")
    html = app.test_client().get("/search").get_data(as_text=True)
    assert f'href="{target}"' in html


def test_nav_shows_my_bookings_link(client):
    assert 'href="/my-bookings"' in client.get("/search").get_data(as_text=True)


def test_unknown_page_shows_friendly_404(client):
    resp = client.get("/does-not-exist")
    assert resp.status_code == 404
    assert "Page not found" in resp.get_data(as_text=True)


def test_every_page_has_skip_link_for_keyboard_users(client):
    assert "Skip to main content" in client.get("/search").get_data(as_text=True)
