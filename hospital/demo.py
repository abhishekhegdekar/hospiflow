"""Realistic demo data so the live site has something to show.

All names and numbers are randomly generated. No real patient data is used.
"""
import random
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Max as models_max
from django.utils import timezone

from . import roles
from .models import (
    Admission, Appointment, AuditLog, Bed, Charge, Department, Dispense, Doctor, LabOrder, LabTest, Medicine, Patient,
    Payment, StockBatch, Vitals, Ward,
)

FIRST_M = ["Aarav", "Vihaan", "Arjun", "Rohan", "Kabir", "Ishaan", "Aditya", "Sai", "Rahul", "Siddharth", "Omkar",
           "Pranav", "Yash", "Nikhil", "Tejas", "Suresh", "Ramesh", "Mahesh", "Vikram", "Ganesh"]
FIRST_F = ["Ananya", "Diya", "Saanvi", "Aditi", "Priya", "Sneha", "Pooja", "Kavya", "Riya", "Neha", "Shruti",
           "Meera", "Asha", "Sunita", "Lata", "Anjali", "Tanvi", "Ishita", "Gauri", "Rutuja"]
LAST = ["Patil", "Sharma", "Deshmukh", "Joshi", "Kulkarni", "Iyer", "Nair", "Shah", "Mehta", "Gupta", "Pawar",
        "Jadhav", "Shinde", "Rao", "Kamath", "Naik", "Pillai", "Verma", "Bhosale", "Gaikwad"]
AREAS = ["Vashi", "Nerul", "Belapur", "Kharghar", "Airoli", "Sanpada", "Panvel", "Thane", "Ghansoli", "Seawoods"]
REASONS = ["Fever and cough", "Chest pain", "Knee pain", "Follow-up visit", "Headache", "Back pain",
           "Child vaccination", "Ear pain", "Breathlessness", "Routine check-up", "Stomach ache", "Skin rash"]
DIAGNOSES = ["Dengue fever", "Pneumonia", "Knee replacement", "Appendicitis", "Typhoid", "Fractured femur",
             "Cardiac monitoring", "Kidney stones", "Severe dehydration", "Post-operative care"]
LAB = [("CBC", 450), ("Lipid profile", 900), ("Chest X-ray", 750), ("MRI knee", 6500), ("ECG", 400),
       ("Blood culture", 1200), ("CT abdomen", 5500), ("Dengue NS1", 1100)]
PHARMACY = [("IV fluids", 650), ("Antibiotics course", 1800), ("Painkillers", 320), ("Insulin", 900)]
PROCEDURES = [("Dressing", 500), ("Physiotherapy session", 800), ("Minor surgery", 18000), ("Endoscopy", 7500)]

DEPARTMENTS = [("General Medicine", 600), ("Cardiology", 1200), ("Orthopaedics", 1000),
               ("Paediatrics", 700), ("Gynaecology", 900), ("ENT", 700)]
DOCTORS = [
    ("doctor", "Neha", "Kulkarni", "General Medicine", "Internal Medicine", "101"),
    ("dr.mehta", "Rajesh", "Mehta", "Cardiology", "Interventional Cardiology", "204"),
    ("dr.iyer", "Lakshmi", "Iyer", "Orthopaedics", "Joint Replacement", "112"),
    ("dr.shaikh", "Imran", "Shaikh", "Paediatrics", "Neonatology", "08"),
    ("dr.desai", "Pooja", "Desai", "Gynaecology", "Obstetrics", "210"),
    ("dr.nair", "Arun", "Nair", "ENT", "Head and Neck Surgery", "115"),
]
MEDICINES = [  # name, generic, form, price, reorder level
    ("Paracetamol 500mg", "Paracetamol", "TABLET", 2, 200), ("Azithromycin 500mg", "Azithromycin", "TABLET", 24, 60),
    ("Amoxicillin 500mg", "Amoxicillin", "CAPSULE", 9, 100), ("Pantoprazole 40mg", "Pantoprazole", "TABLET", 7, 120),
    ("Ceftriaxone 1g", "Ceftriaxone", "INJECTION", 65, 40), ("Ondansetron 4mg", "Ondansetron", "INJECTION", 18, 40),
    ("Normal Saline 500ml", "Sodium chloride 0.9%", "IV", 35, 80), ("Ringer Lactate 500ml", "Compound sodium lactate", "IV", 42, 60),
    ("Insulin Regular 10ml", "Human insulin", "INJECTION", 160, 15), ("Metformin 500mg", "Metformin", "TABLET", 3, 150),
    ("Atorvastatin 10mg", "Atorvastatin", "TABLET", 6, 100), ("Amlodipine 5mg", "Amlodipine", "TABLET", 4, 120),
    ("Cetirizine 10mg", "Cetirizine", "TABLET", 2, 100), ("ORS Sachet", "Oral rehydration salts", "SACHET", 20, 50),
    ("Salbutamol Syrup 100ml", "Salbutamol", "SYRUP", 55, 20), ("Diclofenac Gel 30g", "Diclofenac", "OINTMENT", 85, 15),
    ("Enoxaparin 40mg", "Enoxaparin", "INJECTION", 420, 10), ("Vitamin D3 60K", "Cholecalciferol", "CAPSULE", 30, 40),
]
LAB_TESTS = [  # name, code, price, unit, low, high, sample
    ("Haemoglobin", "HB", 150, "g/dL", 12, 16, "Blood"), ("Total WBC count", "WBC", 200, "×10³/µL", 4, 11, "Blood"),
    ("Platelet count", "PLT", 250, "×10³/µL", 150, 450, "Blood"), ("Fasting blood sugar", "FBS", 120, "mg/dL", 70, 100, "Blood"),
    ("HbA1c", "HBA1C", 550, "%", 4, 5.6, "Blood"), ("Serum creatinine", "CREAT", 250, "mg/dL", 0.6, 1.2, "Blood"),
    ("Total cholesterol", "CHOL", 300, "mg/dL", 125, 200, "Blood"), ("TSH", "TSH", 400, "µIU/mL", 0.4, 4.0, "Blood"),
    ("Serum sodium", "NA", 300, "mmol/L", 135, 145, "Blood"), ("C-reactive protein", "CRP", 500, "mg/L", 0, 6, "Blood"),
    ("Dengue NS1 antigen", "NS1", 900, "", None, None, "Blood"), ("Urine routine", "URINE", 180, "", None, None, "Urine"),
]
TEXT_RESULTS = {"NS1": ["Negative", "Positive"], "URINE": ["Within normal limits", "Pus cells 8-10/hpf, trace protein"]}
SUMMARIES = [
    "Treated with IV fluids and antibiotics. Fever settled by day 3. Discharged in stable condition. Review in OPD after 7 days.",
    "Managed conservatively with analgesics and physiotherapy. Mobilising independently. Continue medicines for 5 days.",
    "Uneventful post-operative recovery. Wound healthy. Suture removal after 10 days. Avoid heavy lifting for 4 weeks.",
    "Platelets recovered with supportive care. Advised oral fluids, rest and a repeat CBC after 3 days.",
]
WARDS = [("General Ward A", "GENERAL", 1500, 12), ("Semi-private B", "SEMI", 3500, 8),
         ("Private Suites", "PRIVATE", 6500, 6), ("ICU", "ICU", 15000, 6)]


def demo_password():
    return getattr(settings, "DEMO_PASSWORD", "HospiFlow@2026")


def _aware(day, hour, minute):
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


def _user(username, first, last, group, password, superuser=False):
    user, _ = User.objects.get_or_create(username=username, defaults={"first_name": first, "last_name": last})
    user.first_name, user.last_name = first, last
    user.is_staff = superuser
    user.is_superuser = superuser
    user.set_password(password)
    user.save()
    user.groups.set([group])
    return user


@transaction.atomic
def seed(reset=False, patients=220, seed_value=42):
    rnd = random.Random(seed_value)
    if reset:
        for model in (Dispense, Payment, LabOrder, Vitals, Charge, StockBatch, Medicine, LabTest, Admission,
                      Appointment, Bed, Ward, Patient, Doctor, Department, AuditLog):
            model.objects.all().delete()
        User.objects.filter(is_superuser=False).delete()

    groups = {name: Group.objects.get_or_create(name=name)[0] for name in roles.ALL_ROLES}
    pw = demo_password()
    # Not a Django superuser: the public demo admin must not reach /django-admin/.
    _user("admin", "Hospital", "Admin", groups[roles.ADMIN], pw)
    _user("reception", "Sunita", "Pawar", groups[roles.RECEPTION], pw)
    lab_user = _user("lab", "Prakash", "More", groups[roles.LAB], pw)
    _user("pharmacy", "Farah", "Khan", groups[roles.PHARMACY], pw)

    depts = {name: Department.objects.get_or_create(name=name, defaults={"consultation_fee": fee})[0]
             for name, fee in DEPARTMENTS}
    doctors = []
    for username, first, last, dept, spec, room in DOCTORS:
        user = _user(username, first, last, groups[roles.DOCTOR], pw)
        doc, _ = Doctor.objects.get_or_create(
            user=user, defaults={"department": depts[dept], "specialization": spec, "room": room}
        )
        doctors.append(doc)

    if not Patient.objects.exists():
        _seed_core(rnd, doctors, patients)
    if not Medicine.objects.exists():
        _seed_extras(rnd, doctors, lab_user)
    ensure_today(force=True, rnd=rnd)


def _seed_core(rnd, doctors, patients):
    beds = []
    for name, wtype, rate, count in WARDS:
        ward = Ward.objects.create(name=name, ward_type=wtype, daily_rate=Decimal(rate))
        prefix = "".join(w[0] for w in name.split())[:2].upper()
        beds += [Bed.objects.create(ward=ward, number=f"{prefix}-{i:02d}") for i in range(1, count + 1)]

    today = timezone.localdate()
    pts = []
    for _ in range(patients):
        gender = rnd.choice("MF")
        first = rnd.choice(FIRST_M if gender == "M" else FIRST_F)
        p = Patient.objects.create(
            full_name=f"{first} {rnd.choice(LAST)}",
            date_of_birth=today - timedelta(days=rnd.randint(1 * 365, 85 * 365)),
            gender=gender,
            phone=f"{rnd.choice('6789')}{rnd.randint(100000000, 999999999)}",
            blood_group=rnd.choice([b for b, _ in Patient.BLOOD_GROUPS]),
            address=f"{rnd.randint(1, 400)}, Sector {rnd.randint(1, 40)}, {rnd.choice(AREAS)}, Navi Mumbai",
            emergency_contact=f"{rnd.choice(FIRST_M + FIRST_F)} {rnd.choice(LAST)}",
            created_at=_aware(today - timedelta(days=rnd.randint(0, 60)), rnd.randint(9, 17), rnd.randint(0, 59)),
        )
        pts.append(p)

    # Past 29 days of OPD visits, all completed (a few no-shows).
    for back in range(29, 0, -1):
        day = today - timedelta(days=back)
        if day.weekday() == 6:  # OPD closed on Sundays
            continue
        for doc in doctors:
            clock = _aware(day, 9, 0)
            for token in range(1, rnd.randint(5, 14) + 1):
                created = clock + timedelta(minutes=rnd.randint(2, 15))
                clock = created
                cancelled = rnd.random() < 0.06
                called = None if cancelled else created + timedelta(minutes=rnd.randint(4, 55))
                Appointment.objects.create(
                    patient=rnd.choice(pts), doctor=doc, date=day, token=token, reason=rnd.choice(REASONS),
                    status=Appointment.CANCELLED if cancelled else Appointment.DONE,
                    created_at=created, called_at=called,
                    completed_at=called + timedelta(minutes=rnd.randint(5, 15)) if called else None,
                )

    # Past admissions (discharged) with itemised bills.
    for _ in range(45):
        bed = rnd.choice(beds)
        start = _aware(today - timedelta(days=rnd.randint(8, 30)), rnd.randint(8, 20), rnd.randint(0, 59))
        end = start + timedelta(days=rnd.randint(1, 6), hours=rnd.randint(1, 10))
        adm = Admission.objects.create(
            patient=rnd.choice(pts), bed=bed, doctor=rnd.choice(doctors), diagnosis=rnd.choice(DIAGNOSES),
            status=Admission.DISCHARGED, admitted_at=start, discharged_at=end, room_rate=bed.ward.daily_rate,
        )
        _add_charges(rnd, adm, start, end)

    # Current admissions occupy roughly 60% of beds; a few beds are being cleaned.
    free_patients = list(pts)
    rnd.shuffle(free_patients)
    for bed in beds:
        roll = rnd.random()
        if roll < 0.6:
            start = timezone.now() - timedelta(days=rnd.randint(0, 5), hours=rnd.randint(1, 20))
            adm = Admission.objects.create(
                patient=free_patients.pop(), bed=bed, doctor=rnd.choice(doctors), diagnosis=rnd.choice(DIAGNOSES),
                admitted_at=start, room_rate=bed.ward.daily_rate,
            )
            _add_charges(rnd, adm, start, timezone.now())
            bed.status = Bed.OCCUPIED
        elif roll < 0.7:
            bed.status = Bed.CLEANING
        bed.save(update_fields=["status"])



def _seed_extras(rnd, doctors, lab_user):
    """Pharmacy, lab, vitals, payments and bookings (added in v2)."""
    today = timezone.localdate()
    now = timezone.now()

    # Pharmacy stock: most medicines healthy, a few low, some batches near or past expiry.
    meds = []
    for i, (name, generic, form, price, reorder) in enumerate(MEDICINES):
        med = Medicine.objects.create(name=name, generic_name=generic, form=form, unit_price=Decimal(price),
                                      reorder_level=reorder)
        meds.append(med)
        low = i in (1, 8, 16)
        for b in range(1 if low else rnd.randint(1, 3)):
            qty = rnd.randint(max(1, reorder // 6), reorder // 2) if low else rnd.randint(reorder, reorder * 4)
            days = rnd.randint(120, 700)
            StockBatch.objects.create(medicine=med, batch_no=f"{name[:3].upper()}{rnd.randint(1000, 9999)}{b}",
                                      expiry_date=today + timedelta(days=days), quantity=qty)
    for med, days in ((meds[3], 20), (meds[6], 45), (meds[12], 55)):
        StockBatch.objects.create(medicine=med, batch_no=f"EXP{rnd.randint(100, 999)}", quantity=rnd.randint(20, 60),
                                  expiry_date=today + timedelta(days=days))
    StockBatch.objects.create(medicine=meds[10], batch_no="OLD2025", quantity=35, expiry_date=today - timedelta(days=12))

    tests = [LabTest.objects.create(name=n, code=c, price=Decimal(p), unit=u, sample=s,
                                    ref_low=None if lo is None else Decimal(str(lo)),
                                    ref_high=None if hi is None else Decimal(str(hi)))
             for n, c, p, u, lo, hi, s in LAB_TESTS]

    def result_for(test):
        if test.ref_low is None:
            return None, rnd.choice(TEXT_RESULTS.get(test.code, ["Normal"]))
        lo, hi = float(test.ref_low), float(test.ref_high)
        span = hi - lo
        roll = rnd.random()
        value = lo - span * rnd.uniform(.05, .3) if roll < .12 else (
            hi + span * rnd.uniform(.05, .5) if roll < .3 else rnd.uniform(lo, hi))
        return Decimal(str(round(max(value, 0), 2))), ""

    from .services import dispense_medicine  # local import avoids a cycle at module load

    for adm in Admission.objects.select_related("patient", "doctor"):
        active = adm.status == Admission.ADMITTED
        end = now if active else adm.discharged_at
        for test in rnd.sample(tests, rnd.randint(1, 3)):
            ordered = adm.admitted_at + timedelta(hours=rnd.randint(1, 30))
            if ordered > end:
                ordered = adm.admitted_at + timedelta(minutes=30)
            value, text = result_for(test)
            pending = active and rnd.random() < .3
            LabOrder.objects.create(
                patient=adm.patient, test=test, ordered_by=adm.doctor, admission=adm,
                priority="URGENT" if rnd.random() < .2 else "ROUTINE", ordered_at=ordered,
                status=LabOrder.ORDERED if pending else LabOrder.COMPLETED,
                result_value=None if pending else value, result_text="" if pending else text,
                resulted_by=None if pending else lab_user,
                resulted_at=None if pending else min(ordered + timedelta(minutes=rnd.randint(40, 300)), end),
            )
            Charge.objects.create(admission=adm, category="LAB", description=test.name, amount=test.price,
                                  created_at=ordered)
        if active:
            for med in rnd.sample(meds[:8], rnd.randint(1, 3)):
                try:
                    dispense_medicine(adm, med, rnd.randint(2, 10))
                except Exception:  # noqa: BLE001 - low stock in demo data is fine
                    pass
            for k in range(rnd.randint(1, 2)):
                _vitals(rnd, adm.patient, now - timedelta(hours=rnd.randint(1, 20)))
            if rnd.random() < .5:
                Payment.objects.create(admission=adm, amount=Decimal(rnd.choice([5000, 10000, 20000])),
                                       method=rnd.choice(["CASH", "UPI", "CARD"]), created_at=adm.admitted_at)
        else:
            adm.discharge_summary = rnd.choice(SUMMARIES)
            adm.save(update_fields=["discharge_summary"])
            total = adm.bill_total
            roll = rnd.random()
            paid = total if roll < .72 else (total * Decimal("0.6") if roll < .92 else Decimal("0"))
            if paid:
                Payment.objects.create(admission=adm, amount=paid.quantize(Decimal("1")), created_at=adm.discharged_at,
                                       method=rnd.choice(["CASH", "UPI", "CARD", "INSURANCE"]),
                                       reference=f"TXN{rnd.randint(100000, 999999)}")

    # Pre-booked appointments in the last 30 days: most attended, some no-shows.
    pts = list(Patient.objects.all())
    for back in range(29, 0, -1):
        day = today - timedelta(days=back)
        if day.weekday() == 6:
            continue
        for doc in doctors:
            last = Appointment.objects.filter(doctor=doc, date=day).aggregate(m=models_max("token"))["m"] or 0
            for k in range(rnd.randint(1, 4)):
                slot = time(11 + k // 4, (k % 4) * 15)
                roll = rnd.random()
                status = Appointment.DONE if roll < .8 else (Appointment.BOOKED if roll < .95 else Appointment.CANCELLED)
                token = None
                if status == Appointment.DONE:
                    last += 1
                    token = last
                arrived = _aware(day, slot.hour, slot.minute) - timedelta(minutes=rnd.randint(0, 10))
                Appointment.objects.create(
                    patient=rnd.choice(pts), doctor=doc, date=day, slot_time=slot, token=token, status=status,
                    reason=rnd.choice(REASONS), booking_code=Appointment.new_booking_code(),
                    booked_at=arrived - timedelta(days=rnd.randint(1, 6)), created_at=arrived,
                    called_at=arrived + timedelta(minutes=rnd.randint(3, 20)) if token else None,
                    completed_at=arrived + timedelta(minutes=rnd.randint(25, 40)) if token else None,
                )
    _top_up_bookings(rnd, pts, today, days=7)

    # Vitals for a few recent OPD patients.
    for appt in Appointment.objects.filter(date__gte=today - timedelta(days=5), status=Appointment.DONE)[:40]:
        _vitals(rnd, appt.patient, appt.called_at or appt.created_at)


def _vitals(rnd, patient, when):
    sick = rnd.random() < .25
    Vitals.objects.create(
        patient=patient, recorded_at=when,
        bp_systolic=rnd.randint(142, 165) if sick else rnd.randint(108, 132), bp_diastolic=rnd.randint(70, 92),
        pulse=rnd.randint(102, 118) if sick and rnd.random() < .5 else rnd.randint(64, 92),
        temperature=Decimal(str(round(rnd.uniform(100.6, 102.4) if sick else rnd.uniform(97.6, 99.2), 1))),
        spo2=rnd.randint(90, 93) if sick and rnd.random() < .4 else rnd.randint(95, 99),
        weight=Decimal(str(round(rnd.uniform(45, 88), 1))),
    )


def _top_up_bookings(rnd, pts, today, days=3):
    """Keep upcoming days populated with bookings so the demo never looks empty."""
    from .services import available_slots

    for ahead in range(1, days + 1):
        day = today + timedelta(days=ahead)
        if day.weekday() == 6 or Appointment.objects.filter(date=day, booking_code__isnull=False).exists():
            continue
        for doc in Doctor.objects.all():
            free = available_slots(doc, day)
            for slot in sorted(rnd.sample(free, min(len(free), rnd.randint(2, 5)))):
                Appointment.objects.create(
                    patient=rnd.choice(pts), doctor=doc, date=day, slot_time=slot, status=Appointment.BOOKED,
                    reason=rnd.choice(REASONS), booking_code=Appointment.new_booking_code(),
                    booked_at=timezone.now() - timedelta(hours=rnd.randint(1, 72)),
                )


def _add_charges(rnd, admission, start, end):
    span = max((end - start).total_seconds(), 3600)
    items = ([("LAB", *rnd.choice(LAB)) for _ in range(rnd.randint(1, 4))]
             + [("PHARMACY", *rnd.choice(PHARMACY)) for _ in range(rnd.randint(1, 3))]
             + ([("PROCEDURE", *rnd.choice(PROCEDURES))] if rnd.random() < 0.4 else []))
    for category, desc, amount in items:
        Charge.objects.create(
            admission=admission, category=category, description=desc, amount=Decimal(amount),
            created_at=start + timedelta(seconds=rnd.uniform(0, span)),
        )


def ensure_today(force=False, rnd=None):
    """Give the live demo a believable OPD queue for *today*.

    The site may be viewed days after it was seeded, so the first request of
    each day fills in today's queue if it is empty. Runs only in demo mode.
    """
    today = timezone.localdate()
    key = f"demo-today:{today}"
    if not force and cache.get(key):
        return
    cache.set(key, True, 60 * 60 * 26)
    if not Patient.objects.exists():
        return
    rnd = rnd or random.Random(today.toordinal())
    pts = list(Patient.objects.all()[:200])
    _top_up_bookings(rnd, pts, today)
    if Appointment.objects.filter(date=today).exclude(slot_time__isnull=False, status=Appointment.BOOKED).exists():
        return
    now = timezone.localtime()
    opened = _aware(today, 9, 0)
    try:
        _fill_today(rnd, pts, now, opened, today)
    except IntegrityError:
        pass  # Another request filled today's queue at the same moment.


def _fill_today(rnd, pts, now, opened, today):
    with transaction.atomic():
        for doc in Doctor.objects.all():
            count = rnd.randint(6, 11)
            done = rnd.randint(2, 4)
            clock = opened
            for token in range(1, count + 1):
                clock += timedelta(minutes=rnd.randint(4, 12))
                created = min(clock, timezone.now())
                if token <= done:
                    called = created + timedelta(minutes=rnd.randint(5, 30))
                    status, completed = Appointment.DONE, called + timedelta(minutes=8)
                elif token == done + 1:
                    called, status, completed = created + timedelta(minutes=rnd.randint(5, 30)), Appointment.IN_CONSULT, None
                else:
                    called, status, completed = None, Appointment.WAITING, None
                if called and called > now:
                    called = now
                if completed and completed > now:
                    completed = now
                # Every third patient pre-booked a slot online and checked in on arrival.
                booked = {}
                if token % 3 == 0:
                    booked = {
                        "slot_time": (datetime.combine(today, time(9, 0)) + timedelta(minutes=15 * (token - 1))).time(),
                        "booking_code": Appointment.new_booking_code(),
                        "booked_at": timezone.now() - timedelta(days=rnd.randint(1, 5)),
                    }
                Appointment.objects.create(
                    patient=rnd.choice(pts), doctor=doc, date=today, token=token, reason=rnd.choice(REASONS),
                    status=status, created_at=created, called_at=called, completed_at=completed, **booked,
                )
            # A few patients who booked a later slot today and haven't arrived yet.
            from .services import available_slots
            later = [t for t in available_slots(doc, today) if t >= time(11, 0)]
            for slot in sorted(rnd.sample(later, min(len(later), rnd.randint(1, 3)))):
                if Appointment.objects.filter(doctor=doc, date=today, slot_time=slot).exists():
                    continue
                Appointment.objects.create(
                    patient=rnd.choice(pts), doctor=doc, date=today, slot_time=slot, status=Appointment.BOOKED,
                    reason=rnd.choice(REASONS), booking_code=Appointment.new_booking_code(),
                    booked_at=timezone.now() - timedelta(days=1),
                )
