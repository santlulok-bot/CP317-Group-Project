"""Database connection helpers (SQLite).

schema.sql is the shared contract between features: the users table belongs
to Zeeshan (ACC-1/ACC-4), the cars table and car seed data to Aryan (ADMIN-1.1).
If a column is renamed, update every feature that reads it.
"""
import sqlite3

import click
from flask import current_app, g


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(
            current_app.config["DATABASE"],
            detect_types=sqlite3.PARSE_DECLTYPES,
        )
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(with_demo_data=False):
    db = get_db()
    with current_app.open_resource("schema.sql") as f:
        db.executescript(f.read().decode("utf8"))
    if with_demo_data:
        load_demo_data()


def load_demo_data():
    """Seed data: the starting car fleet (ADMIN-1.1, Aryan) plus one test
    account per role (ACC-4.1, Zeeshan)."""
    from werkzeug.security import generate_password_hash

    db = get_db()
    with current_app.open_resource("demo_data.sql") as f:
        db.executescript(f.read().decode("utf8"))
    users = [
        ("Alex", "Chen", "alex@example.com", "demo1234", "C1234-56789-04821", "customer"),
        ("Sam", "Patel", "staff@example.com", "staff1234", None, "staff"),
        ("Morgan", "Lee", "manager@example.com", "manager1234", None, "manager"),
    ]
    for first, last, email, password, licence, role in users:
        db.execute(
            "INSERT INTO users (first_name, last_name, email, password_hash, licence_number, role)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (first, last, email, generate_password_hash(password), licence, role),
        )
    db.commit()


@click.command("init-db")
@click.option("--demo", is_flag=True, help="Also load sample cars and a demo customer.")
def init_db_command(demo):
    """Create fresh tables (deletes existing data)."""
    init_db(with_demo_data=demo)
    click.echo("Database ready" + (" with demo data." if demo else "."))


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
