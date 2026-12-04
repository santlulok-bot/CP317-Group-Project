# DriveEasy — Online Car Rental System

CP317A Software Engineering · Group 24  
Jafet Santiago Haad Arevalo (Product Owner) · Zeeshan Mustufa · Aryan Dhir

DriveEasy is a Flask car-rental web app. It uses Python 3.10 or newer, Flask 3, and SQLite (included with Python); pytest is used for tests.

## Setup and run

Install Python 3.10+ first. From the project root, create and activate a virtual environment, install the listed packages, set a random secret key, and initialize the demo database.

**Windows (PowerShell)**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:SECRET_KEY = (python -c "import secrets; print(secrets.token_hex(32))")
flask --app driveeasy init-db --demo
flask --app driveeasy run
```

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
flask --app driveeasy init-db --demo
flask --app driveeasy run
```

Open <http://127.0.0.1:5000>. The app stores its SQLite database at `instance/driveeasy.sqlite`. Set `SECRET_KEY` to a randomly generated value in the environment before starting Flask; the commands above generate one for the current terminal session. For a persistent deployment, configure a securely stored random value. Never use or commit a literal example secret.

**Warning:** `flask --app driveeasy init-db` recreates the schema and deletes existing database data. Run it only for a fresh/demo database when you are willing to lose that data. `--demo` also loads the sample fleet and three accounts below. It does not add rental-history examples. To add sample past, upcoming, and cancelled bookings for Alex, run this once after initialization:

```bash
flask --app driveeasy bookings seed-demo
```

Each sample booking's dates are calculated relative to the day you run the command; run it once per fresh demo database.

## Seeded test accounts
These accounts are created by `init-db --demo`:

| Role | Email | Password |
|---|---|---|
| Customer (Alex Chen) | `alex@example.com` | `demo1234` |
| Staff (Sam Patel) | `staff@example.com` | `staff1234` |
| Manager (Morgan Lee) | `manager@example.com` | `manager1234` |

## Features and project paths

Customers can register, manage their profile, search/filter cars, review vehicle details and prices, make bookings, view their own booking history, and cancel eligible future bookings. Staff can add, edit, remove, and update vehicle availability. Managers can use the staff tools and view all three reports. New reservations are confirmed in the app, but the displayed payment area is a placeholder: no payment is charged and no refund is processed.

Core files are under `driveeasy/`: `auth.py` (accounts and roles), `profile.py` (profile), `cars.py` (search and details), `rental.py` (date, availability, and price rules), `booking.py` (reservation), `bookings.py` and `cancellation.py` (history and cancellation), `staff.py` (fleet management), `reports.py` (manager reports), `db.py` (SQLite setup/CLI), `schema.sql` (tables), `demo_data.sql` (sample cars), `templates/`, and `static/`. Tests are in `tests/`.

Feature ownership from the group README: ACC-1/ACC-4 accounts and sign-in — Zeeshan; ADMIN-1 manage cars and UI-1 search — Aryan; UI-4 car details and ADMIN-2 availability — Santiago; UI-2 booking — Aryan (booking) and Zeeshan (integration tests); ACC-2 profile and UI-3 cancellation — Zeeshan; ACC-3 booking history — Aryan; REP-1 daily summary and REP-2 vehicle demand — Santiago and Zeeshan respectively; REP-3 customer preferences — Aryan; SYS-1 integration — all.

## Manager reports

Sign in as the manager and open **Reports** from Manage Cars. Each report is also available directly:

| Report | URL and behavior |
|---|---|
| REP-1 Daily Rental Summary | `/staff/reports/daily?date=YYYY-MM-DD` — pick-ups and returns on that day; defaults to today. |
| REP-2 Vehicle Demand Report | `/staff/reports/demand?from=YYYY-MM-DD&to=YYYY-MM-DD` — rental counts by vehicle type, using inclusive pick-up dates; defaults to the last 90 days. |
| REP-3 Customer Preference Report | `/staff/reports/preferences?from=YYYY-MM-DD&to=YYYY-MM-DD` — vehicle-type and rental-length trends; defaults to the last 90 days. Groups with fewer than three rentals are suppressed. |

All reports count confirmed bookings only; cancelled bookings are excluded. REP-3 displays aggregate information, not customer names or contact details.

## Rental and payment notes

Pick-up cannot be in the past; the return date must be after pick-up, and a rental can be no longer than 30 days. The return date is exclusive for day-count and availability calculations, so another rental may start on that date. Quotes add the configured 13% Ontario HST. The payment box is a non-functional placeholder; this project does not process charges or refunds.

## Tests

With the virtual environment active, run:

```bash
python -m pytest -q
```

The suite has 318 tests and all of them pass on this build. They cover the date and price rules, availability, booking concurrency, cancellation, role checks, fleet management and the three manager reports.

## Final documents

The submission folder also contains the Section 4 Design Document (DOCX and PDF), the Section 5 User Manual (DOCX and PDF), and the final demonstration video.
