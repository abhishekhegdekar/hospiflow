# Talking about HospiFlow in an interview

**One-line pitch:** "HospiFlow is a hospital operations system I built in Django. It cuts OPD waiting with a live token queue and QR check-in for booked patients, stops beds from being double-allocated, dispenses medicines from the batch that expires first, flags abnormal lab results, and has the bill ready the moment a patient is discharged, with privacy built in."

## Questions you're likely to get

**Why did you build it?**
I saw the waiting and admission delays first-hand at a hospital while my grandmother was being treated, and I wanted to solve those real problems.

**How do you stop two receptionists giving out the same token?**
`services.book_appointment` runs inside a database transaction and locks the doctor's row with `select_for_update()`, so the second booking waits for the first one to finish. A unique constraint on (doctor, date, token) is a final safety net.

**How do you stop a bed being given to two patients?**
The same idea. `admit_patient` locks the bed row and checks again that it's available. There's also a conditional unique constraint: only one *active* admission per bed, enforced by the database itself.

**How is the bill calculated?**
Room rent = ward rate × days stayed (a minimum of 1), with the rate fixed at admission. Lab, pharmacy and procedure charges are added as line items during the stay.

**How does slot booking work, and how is a slot never double-booked?**
`available_slots` builds a doctor's 15-minute slots from their OPD hours and removes taken or past ones. `book_slot` locks the doctor row, and a conditional unique constraint on (doctor, date, slot time), ignoring cancelled bookings, backs it up. Each booking gets an 8-character code with no look-alike characters (no 0/O or 1/I). The QR code on the slip simply opens the check-in page for that code, and `check_in` gives the patient the next token.

**How does the pharmacy decide which stock to use?**
FEFO, first expiry first out. `dispense_medicine` locks the medicine's usable batches ordered by expiry date and takes from the earliest one first, skipping expired batches. It refuses if there isn't enough stock, and it creates a pharmacy charge on the patient's bill in the same transaction, so stock and billing can't disagree.

**How are lab results flagged?**
Each test stores a normal range. `record_lab_result` compares the numeric result with it and stores High, Low or Normal. Urgent orders appear first in the worklist, and turnaround time is measured from order to result.

**How do payments and the balance work?**
Payments (cash, UPI, card, insurance) are recorded against an admission. `record_payment` won't accept more than the balance due. The list pages compute totals and paid amounts in one SQL query with a subquery, so they don't run one query per row.

**What did you do about privacy?**
Role-based access, phone masking, an audit log that can't be edited, a 30-minute idle sign-out, login lockout, a strict CSP, no-store caching on patient pages, CSV formula-injection protection, and a public display that never shows names.

**How did you make it fast?**
Business logic sits in a service layer. `select_related` avoids extra queries, and an annotated queryset (`with_totals`) computes bill totals in SQL instead of one query per row. Averages are calculated in the database. The waiting-room TV polls every few seconds, so I rewrote its feed from one query per doctor (24 queries) to a fixed 7 by fetching all active tokens at once and grouping them in Python. Dashboard counts use conditional aggregates (`Count(filter=Q(...))`), and I added indexes for the busiest filters. Tests set a query budget so a slow page can't sneak back in.

**How does dark mode work without a flash of the wrong colours?**
A tiny script in the page head reads the saved choice (or the device setting) and sets `data-bs-theme` before anything is drawn. All colours are CSS variables, so the dark theme only redefines the variables. The charts listen for the theme change and recolour themselves.

**How is it tested and deployed?**
There are 65 Django tests, which GitHub Actions runs against PostgreSQL. It's deployed on Render with Neon PostgreSQL, WhiteNoise serves the static files, Gunicorn runs the app, and a health-check endpoint is monitored by UptimeRobot.

**What would you add next?**
SMS or WhatsApp reminders for bookings, insurance pre-authorisation, ABDM health ID integration, and two-factor login for admins.

## Code to know well before the interview
1. `hospital/services.py` (business rules)
2. `hospital/models.py` (data model and constraints)
3. `hospital/roles.py` (access control)
4. `hospital/middleware.py` (security headers)
