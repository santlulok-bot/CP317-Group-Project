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
| Manager | `manager@example.com` | `manager1234` |

To fill **My Bookings** with sample past, upcoming and cancelled rentals for the demo customer (handy for the demo video), run this after `init-db`:
```
flask --app driveeasy bookings seed-demo
```

`init-db` wipes the database, so run it again any time you want fresh demo data.

## Run the tests

```bash
python -m pytest -v
```
GitHub Actions also runs every test automatically on each upload (see the **Actions** tab).

## Stories in this code

| Story | Sprint | Built by | Where |
|---|---|---|---|
| ACC-1 / ACC-4 Accounts and sign-in | 1 | Zeeshan | `auth.py`, `templates/auth/`, `tests/test_auth.py` |
| ADMIN-1 Manage Cars | 1 | Aryan | `staff.py`, `templates/staff/`, `tests/test_admin.py` |
| UI-1 Search Cars | 1 | Aryan | `cars.py` (search), `tests/test_search.py` |
| UI-4 View Car Details | 1 | Santiago | `cars.py` (detail), `tests/test_details.py` |
| UI-2 Book a Car | 2 | Aryan (booking), Zeeshan (integration tests) | `booking.py`, `tests/test_reserve.py`, `tests/test_zeeshan_booking_integration.py` |
| ACC-2 Manage Customer Profile | 2 | Zeeshan | `profile.py`, `templates/auth/profile.html`, `tests/test_profile.py` |
| ACC-3 View Rental History | 2 | Aryan | `bookings.py`, `templates/bookings/my_bookings.html`, `tests/test_history.py` |
| UI-3 Cancel a Booking | 2 | Zeeshan | `cancellation.py`, `templates/bookings/cancel.html`, `tests/test_cancellation.py` |
| ADMIN-2 Update Car Availability | 2 | Santiago | `staff.py` (`set_status`), `templates/staff/status.html`, `tests/test_availability.py` |
| REP-1 Daily Rental Summary | 3 | Santiago | `reports.py` (`daily`), `templates/reports/daily.html`, `tests/test_reports_daily.py` |
| REP-2 Vehicle Demand Report | 3 | Zeeshan | `reports.py` (`demand`), `templates/reports/demand.html`, `tests/test_demand.py` |
| REP-3 Customer Preference Report | 3 | Aryan | `reports.py` (`preferences`), `templates/reports/preferences.html`, `tests/test_reports_preferences.py` |
| SYS-1 System Integration | 3 | All | Reports nav + `manager_required` in `auth.py`, `tests/test_sprint3_integration.py` (end-to-end), this README |

## Manager reports (Sprint 3)

Log in as `manager@example.com` / `manager1234` and click **Reports** in the staff nav (or the Reports button on Manage Cars).
Only manager accounts can open them; staff and customers get a 403 page, even by typing the URL.

| Report | URL | What it shows |
|---|---|---|
| Daily Rental Summary (REP-1) | `/staff/reports/daily?date=YYYY-MM-DD` | Cars picked up and returned on one day, with totals. Defaults to today. |
| Customer Preference Report (REP-3) | `/staff/reports/preferences?from=...&to=...` | Car types ranked by rentals, average rental length and length groups. Defaults to the last 90 days. Groups with fewer than 3 rentals are hidden so no customer can be identified. |

Every report counts **confirmed** bookings only; cancelled bookings stay in the database but are left out.
To see the reports with data, run `flask --app driveeasy bookings seed-demo` after `init-db --demo`, or make a few bookings as the demo customer.

## Final delivery checklist

1. `pip install -r requirements.txt`
2. `flask --app driveeasy init-db --demo` then `flask --app driveeasy bookings seed-demo`
3. `python -m pytest -q`: every test should pass (309 at the end of Sprint 3)
4. `flask --app driveeasy run` and walk through: register → search → details → book → My Bookings → cancel, then staff (Manage Cars, availability) and manager (Reports)

## Project layout

```
driveeasy/
  __init__.py      app setup; registers every feature (blueprint)
  db.py            database connection + init-db command
  schema.sql       tables: users (Zeeshan), cars (Aryan), reservations
  demo_data.sql    car seed data - the starting fleet           (Aryan, ADMIN-1.1)
  auth.py          register / log in / log out / role checks       (Zeeshan, ACC-1 / ACC-4)
  security.py      CSRF check shared by every form
  rental.py        shared date, availability and price rules
  cars.py          UI-1 Search Cars + UI-4 View Car Details
  staff.py         ADMIN-1 Manage Cars (staff only)
  booking.py       UI-2 Book a Car + confirmation (Sprint 2)
  bookings.py      ACC-3 My Bookings; cancellation.py adds UI-3 Cancel
  profile.py       ACC-2 Manage Customer Profile
  reports.py       REP-1 / REP-3 manager reports; REP-2 goes here (Sprint 3)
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
   - `bookings.my_bookings` → **My Bookings** (UI-3)
   - `auth.profile` → **Profile**
   - `reports.index` → **Reports** in the staff nav (managers only)
   - `reports.demand` → REP-2 shows up on the Reports page (Zeeshan)
6. Keep these names when replacing the login code: `g.user`, `login_required`, `staff_required`, `manager_required`.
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
