"""Database connection helpers (SQLite).

Owner of the schema: Zeeshan (car inventory DB story). The tables in
schema.sql are the shared contract the search and booking pages rely on;
if a column is renamed, update cars.py and booking.py to match.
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
    """Temporary sample data so the pages can be tried out.
    Replace with Zeeshan's seed script once it is ready."""
    from werkzeug.security import generate_password_hash

    db = get_db()
    with current_app.open_resource("demo_data.sql") as f:
        db.executescript(f.read().decode("utf8"))
    db.execute(
        "INSERT INTO users (first_name, last_name, email, password_hash, licence_number, role)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        ("Alex", "Chen", "alex@example.com", generate_password_hash("demo1234"),
         "C1234-56789-04821", "customer"),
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
