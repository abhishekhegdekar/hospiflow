# HospiFlow: Hospital Patient Flow & Operations System

HospiFlow is a web app that helps a hospital run its day: OPD tokens and pre-booked appointments, ward beds, lab tests, pharmacy stock, inpatient billing and patient records, with an operations dashboard for management. Privacy is built in from the start.

**Live demo:** [hospiflow-yt3r.onrender.com](https://hospiflow-yt3r.onrender.com) · **Demo password:** `HospiFlow@2026` (accounts: `admin`, `reception`, `doctor`, `lab`, `pharmacy`)

![Dashboard](docs/screenshots/dashboard.png)

## The problem

Anyone who has waited at a busy hospital has seen these problems:

| Problem | What HospiFlow does |
|---|---|
| Patients wait in OPD without knowing when their turn will come | A digital **token queue** for each doctor, plus a **waiting-room TV display** that shows only token numbers, never names |
| Bed availability is tracked on paper or by phone, so admissions are slow | A live **bed board** for each ward. Allocation uses a **row lock plus a database constraint**, so the same bed can never go to two patients |
| Discharge is delayed while the bill is put together | A **running bill**: lab, pharmacy and procedure charges are added during the stay, and room rent is calculated automatically, so the final bill is ready when the patient is discharged |
| Patient data is visible to everyone and nobody knows who opened what | **Role-based access**, masked phone numbers and a **tamper-proof audit log** of every view, edit and export |
| Patients queue at the counter even when they booked ahead | **Online time-slot booking** with a **QR booking slip**. Scanning the QR (or typing the code) checks the patient in and gives them a token in seconds |
| Medicines run out or expire on the shelf | **Pharmacy stock by batch** with reorder alerts and an expiry watch. Dispensing always uses the batch that **expires first (FEFO)** and bills the patient automatically |
| Lab results are lost on paper and abnormal values are missed | A **lab worklist** with urgent-first ordering, results checked against the normal range (**High / Low flags**) and a printable lab report |
| Management has no live picture of operations | A **dashboard** with OPD trends, average wait time, bed occupancy, department load and revenue mix |

## Features

- **Five roles:** Admin (dashboard, exports, audit log), Reception (registration, tokens, bookings, admissions), Doctor (own queue, notes, lab orders, discharge), Lab (worklist and results) and Pharmacy (stock and dispensing). Each role sees only its own menu and lands on its own home screen.
- **Patient records:** a unique health ID (UHID) for every patient, search by name, UHID or phone, duplicate detection, Indian mobile number validation and a full visit and admission history.
- **OPD queue:** daily token numbers for each doctor, safe even when two people book at the same moment. A **printable token slip** shows how many patients are ahead. Doctors use "call next", consultation notes and no-show handling. Queue pages refresh automatically but stop when nobody is using them, so the privacy sign-out still happens.
- **Appointments:** book a doctor's 15-minute slot up to 30 days ahead (free slots load live), a booking slip with a **QR code**, check-in by QR or code, a 7-day calendar strip and no-show tracking. Two staff can never book the same slot.
- **Vitals:** BP, pulse, temperature, SpO₂ and weight with automatic alerts (for example BP ≥ 140 or SpO₂ < 94).
- **Laboratory:** a catalogue of 12 tests with normal ranges, routine and urgent orders, a worklist, results flagged High / Low / Normal, turnaround time and a printable report. Tests for inpatients are added to their bill.
- **Pharmacy:** medicines with batch numbers and expiry dates, receiving stock, reorder levels, an expiry watch, and **FEFO dispensing** (first expiry, first out) that adds the cost to the patient's bill.
- **Beds and billing:** a colour-coded bed board, admit and discharge, a cleaning state between patients, itemised charges, **part payments** (cash, UPI, card, insurance), a balance due, a printable bill and a **discharge summary**.
- **CSV exports** for patients, OPD visits (by date range), admissions with billing, and the audit log. Exports are protected against Excel formula injection.
- **REST API** (read only, login required): `/api/v1/patients/`, `/api/v1/queue/today/`, `/api/v1/beds/availability/`
- **Responsive UI:** works on phones, tablets and desktops. On phones, tables turn into cards and the sidebar becomes a slide-out menu.
- **Smooth to use:** light and dark themes (follows the device, with a toggle), quick patient search from any page (press `/`), smooth page transitions, a loading bar and button spinners so every click gets feedback, and animated dashboard numbers. All animation is switched off for users who ask their device for reduced motion.

## Privacy and security

- Role-based access control on every view and API endpoint
- Data minimisation: phone numbers are masked in lists, the API never returns phone numbers or addresses, and the public display shows only tokens
- An audit log that cannot be edited or deleted, even from the admin panel
- Sessions expire after 30 minutes of inactivity and when the browser closes. Accounts lock for 15 minutes after 5 failed sign-ins
- A strict Content-Security-Policy (no inline scripts), HSTS, secure cookies, CSRF protection, `X-Frame-Options: DENY` and `Cache-Control: no-store` on patient pages
- All frontend libraries are self-hosted, so no third-party requests and no tracking
- Secrets come from environment variables and are never stored in the code
- Safe redirects (no open-redirect links), a JSON-only API with rate limiting, and protection against two staff booking or admitting at the same moment

## Tech stack

Python 3.13 · Django 6 · Django REST Framework · PostgreSQL (SQLite locally) · Bootstrap 5 · Chart.js · WhiteNoise · Gunicorn · Docker · GitHub Actions CI

## Project structure

```
hospiflow/
├── config/                  # Django project settings and root URLs
├── hospital/                # The main app
│   ├── models.py            # Patients, appointments, beds, billing, payments, vitals, lab, pharmacy, audit log
│   ├── services.py          # Business rules (tokens, slots, bed locking, billing, FEFO, lab flags): tested and reused
│   ├── roles.py             # Role-based access decorator
│   ├── forms.py             # Validation (phone, date of birth, amounts)
│   ├── exports.py           # Safe CSV export
│   ├── middleware.py        # Security headers, demo data refresh
│   ├── demo.py              # Generates realistic fictional demo data
│   ├── views/               # One module per area: patients, opd, bookings, beds, lab, pharmacy, dashboard, audit
│   ├── api/                 # REST API serializers and views
│   ├── templatetags/        # ₹ formatting, phone masking, status colours
│   └── tests/               # 65 unit, integration and regression tests
├── templates/               # HTML templates (base layout, pages, partials)
├── static/                  # CSS, JS and self-hosted vendor libraries
├── .github/workflows/ci.yml # Runs the tests on every push
├── Dockerfile, docker-compose.yml, render.yaml, build.sh
└── requirements.txt
```

## Run it locally

You need **Python 3.12 or newer** (download it from python.org if `python3 --version` shows an older version).

```bash
cd hospiflow
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo         # creates demo accounts and fictional data
python manage.py runserver
```

Open http://127.0.0.1:8000 and sign in with `admin` / `HospiFlow@2026`.

Run the tests with `python manage.py test`.

With Docker and PostgreSQL instead: `docker compose up --build`, then open http://localhost:8000.

## Deploy (free)

See [docs/DEPLOY.md](docs/DEPLOY.md). The short version is Render (app) + Neon (PostgreSQL) + UptimeRobot (keeps the app awake).

## Screenshots

| Bed board | Waiting-room display |
|---|---|
| ![Bed board](docs/screenshots/bed-board.png) | ![Display](docs/screenshots/waiting-room-display.png) |

| Pharmacy stock | Lab report |
|---|---|
| ![Pharmacy](docs/screenshots/pharmacy.png) | ![Lab report](docs/screenshots/lab-report.png) |

| Booking slip with QR | Inpatient bill and payments |
|---|---|
| ![Booking slip](docs/screenshots/booking-slip.png) | ![Admission](docs/screenshots/admission.png) |

| Dark theme | |
|---|---|
| ![Dark dashboard](docs/screenshots/dashboard-dark.png) | |

| Login | Mobile |
|---|---|
| ![Login](docs/screenshots/login.png) | <img src="docs/screenshots/mobile-dashboard.png" width="220" alt="Mobile dashboard"> |

## Quality

- 65 automated tests cover business rules (tokens, slot booking, bed locking, billing, payments, FEFO dispensing, lab flags, vitals), access control for all five roles, privacy, query budgets for busy pages and the bugs found in QA. GitHub Actions runs them against PostgreSQL on every push.
- Every page was checked for all five roles in Chrome on desktop (1440px) and mobile (390px), in light and dark themes, in production mode, with no console errors and no sideways scrolling.
- List pages load bill totals in a single query instead of one query per row. The waiting-room TV feed, which refreshes constantly, uses a fixed number of queries however many doctors there are, and the busiest filters (today's queue, pending lab work, stock expiry, audit log) have database indexes.
- Keyboard friendly: a skip link, visible focus outlines, and `/` to jump to search.

## Possible next steps

SMS or WhatsApp reminders for bookings, insurance (TPA) pre-authorisation, ABDM (Ayushman Bharat Digital Mission) health ID integration, and two-factor login for admins.

---

Made by **Abhishek Hegdekar** · [GitHub](https://github.com/abhishekhegdekar) · [LinkedIn](https://linkedin.com/in/abhishek-hegdekar)

All patient and staff data in this project is randomly generated.
