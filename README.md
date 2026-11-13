# DriveEasy – Online Car Rental System

CP317A Software Engineering · Group 24
Jafet Santiago Haad Arevalo (Product Owner) · Zeeshan Mustufa · Aryan Dhir

Built with **Python 3.10+, Flask and SQLite**.

## Run it

**Windows (PowerShell)**
```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
flask --app driveeasy init-db --demo
flask --app driveeasy run --debug
```

**Mac / Linux**
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
flask --app driveeasy init-db --demo
flask --app driveeasy run --debug
```

Open http://127.0.0.1:5000.

| Test account | Email | Password |
|---|---|---|
| Customer | `alex@example.com` | `demo1234` |
| Staff | `staff@example.com` | `staff1234` |

`init-db` wipes the database, so run it again any time you want fresh demo data.

To fill **My Bookings** with sample past, upcoming and cancelled rentals for the demo customer (handy for the demo video), run this after `init-db`:
```
flask --app driveeasy bookings seed-demo
```

## Run the tests

```bash
python -m pytest -v
```
GitHub Actions also runs every test automatically on each upload (see the **Actions** tab).

## Sprint 1 stories in this code

| Story | Owner | Where |
|---|---|---|
| UI-1 Search Cars | Aryan | `cars.py` (search), `templates/cars/search.html` |
| ADMIN-1 Manage Cars | Aryan | `staff.py`, `templates/staff/`, cars table + seed data |
| UI-4 View Car Details | Santiago | `cars.py` (detail), `templates/cars/detail.html` (starter version in place) |
| ACC-1 / ACC-4 Accounts and sign-in | Zeeshan | `auth.py` (placeholder to replace), users table |
| UI-2 Book a Car | Sprint 2 | `booking.py` (built early, working and tested) |

## Sprint 2 stories in this code

| Story | Owner | Where |
|---|---|---|
| ACC-3 View Rental History (My Bookings) | Aryan | `bookings.py`, `templates/bookings/my_bookings.html` |
| UI-3 Cancel a Booking | Zeeshan | add a route named `cancel` to `bookings.py`; the Cancel button then appears on My Bookings |

## Project layout

```
driveeasy/
  __init__.py      app setup; registers every feature (blueprint)
  db.py            database connection + init-db command
  schema.sql       tables: users (Zeeshan), cars (Aryan), reservations
  demo_data.sql    car seed data - the starting fleet           (Aryan, ADMIN-1.1)
  auth.py          log in / log out / role checks - PLACEHOLDER (Zeeshan replaces, ACC-1 / ACC-4)
  security.py      CSRF check shared by every form
  rental.py        shared date, availability and price rules
  cars.py          UI-1 Search Cars + UI-4 car details
  staff.py         ADMIN-1 Manage Cars (staff only)
  booking.py       UI-2 Book a Car + confirmation (Sprint 2)
  bookings.py      ACC-3 My Bookings / rental history (Sprint 2); UI-3 cancel route goes here
  templates/base.html   shared layout and navigation
  static/style.css      shared styles
tests/             pytest tests, one file per feature
```

## Adding your feature (for teammates)

1. Make a new file in `driveeasy/` with a Blueprint, e.g. `bookings.py` with `bp = Blueprint("bookings", __name__)`.
2. Register it in `driveeasy/__init__.py` next to the others.
3. Make your templates `{% extends 'base.html' %}` and put content in `{% block content %}`.
4. Forms that change data need `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">`, and the route calls `check_csrf()` from `security.py`.
5. The nav bar links appear by themselves once these endpoint names exist:
   - `bookings.my_bookings` → **My Bookings** (ACC-3, done)
   - `bookings.cancel` → **Cancel** button on each upcoming booking (UI-3)
   - `auth.profile` → **Profile**
   - `auth.register` → "Create an account" link on the login page (ACC-1)
   - `staff.reports` → **Reports** in the staff nav
6. Keep these names when replacing the login code: `g.user`, `login_required`, `staff_required`.
7. Car status is `available`, `unavailable` or `removed`. Removed cars are kept for booking history but hidden everywhere.
8. Cancelling a booking = set `reservations.status` to `'cancelled'`. Search automatically treats the car as free again.

## Git workflow

Work on your own branch, then open a pull request into `main`:
```bash
git checkout -b your-name/feature
git add .
git commit -m "Short description"
git push -u origin your-name/feature
```
