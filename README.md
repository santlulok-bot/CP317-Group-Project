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

Open http://127.0.0.1:5000. Demo customer: `alex@example.com` / `demo1234`.
`init-db` wipes the database, so run it again any time you want fresh demo data.

## Run the tests

```bash
python -m pytest -v
```

## Project layout

```
driveeasy/
  __init__.py      app setup; registers every feature (blueprint)
  db.py            database connection + init-db command
  schema.sql       tables: users, cars, reservations           (Zeeshan)
  demo_data.sql    temporary sample cars                       (replace with Zeeshan's seed data)
  auth.py          log in / log out - PLACEHOLDER              (Zeeshan replaces, ACC-1)
  rental.py        shared date, availability and price rules   (Aryan)
  cars.py          UI-1 Search Cars + car details              (Aryan)
  booking.py       UI-2 Reserve a Car + confirmation           (Aryan)
  templates/base.html   shared layout and navigation           (Aryan)
  static/style.css      shared styles                          (Aryan)
tests/             pytest tests, one file per feature
```

## Adding your feature (for teammates)

1. Make a new file in `driveeasy/` with a Blueprint, e.g. `bookings.py` with `bp = Blueprint("bookings", __name__)`.
2. Register it in `driveeasy/__init__.py` next to the others.
3. Make your templates `{% extends 'base.html' %}` and put content in `{% block content %}`.
4. The nav bar links appear by themselves once these endpoint names exist:
   - `bookings.my_bookings` → **My Bookings** (Santiago, UI-3)
   - `auth.profile` → **Profile** (Zeeshan)
   - `auth.register` → "Create an account" link on the login page (Zeeshan, ACC-1)
5. Booking and search rely on `g.user` and `login_required` from `auth.py`, so keep those two names when replacing the login code.
6. Cancelling a booking = set `reservations.status` to `'cancelled'`. Search automatically treats the car as free again.

## Git workflow

Work on your own branch, then open a pull request into `main`:
```bash
git checkout -b your-name/feature
git add .
git commit -m "Short description"
git push -u origin your-name/feature
```
