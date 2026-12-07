"""Business rules for HospiFlow.

Views stay thin; anything that changes hospital state goes through here so the
rules (token order, one patient per bed, billing) live in one tested place.
"""
from datetime import datetime, timedelta

from django.db import IntegrityError, transaction
from django.db.models import F, Max, Sum
from django.utils import timezone

from .models import (
    Admission, Appointment, AuditLog, Bed, Charge, Dispense, Doctor, LabOrder, LabTest, Medicine, Patient, Payment,
    StockBatch,
)
from .templatetags.hospiflow import inr

BOOKING_WINDOW_DAYS = 30


class ServiceError(Exception):
    """A business rule was broken; the message is safe to show to staff."""


def audit(user, action, target, detail=""):
    AuditLog.objects.create(
        user=user if getattr(user, "is_authenticated", False) else None,
        action=action,
        target=str(target)[:120],
        detail=str(detail)[:255],
    )


# --- OPD queue ---------------------------------------------------------------

def _next_token(doctor, day):
    """Caller must hold the doctor row lock."""
    last = Appointment.objects.filter(doctor=doctor, date=day).aggregate(m=Max("token"))["m"] or 0
    return last + 1


@transaction.atomic
def book_appointment(patient: Patient, doctor: Doctor, reason: str = "", user=None) -> Appointment:
    """Issue the next token for this doctor today.

    The doctor row is locked so two receptionists booking at the same moment
    cannot receive the same token number.
    """
    Doctor.objects.select_for_update().get(pk=doctor.pk)
    today = timezone.localdate()
    if Appointment.objects.filter(patient=patient, doctor=doctor, date=today, status=Appointment.BOOKED).exists():
        raise ServiceError(f"{patient.full_name} has a booking with {doctor} today. Check them in from Bookings instead.")
    if Appointment.objects.filter(
        patient=patient, doctor=doctor, date=today, status__in=[Appointment.WAITING, Appointment.IN_CONSULT]
    ).exists():
        raise ServiceError(f"{patient.full_name} already has an active token with {doctor} today.")
    appt = Appointment.objects.create(
        patient=patient, doctor=doctor, date=today, token=_next_token(doctor, today), reason=reason
    )
    audit(user, "BOOK", appt.patient.uhid, f"Token {appt.token} with {doctor}")
    return appt


@transaction.atomic
def call_next(doctor: Doctor, user=None):
    """Finish the current consultation (if any) and call the lowest waiting token."""
    Doctor.objects.select_for_update().get(pk=doctor.pk)
    today = timezone.localdate()
    now = timezone.now()
    Appointment.objects.filter(doctor=doctor, date=today, status=Appointment.IN_CONSULT).update(
        status=Appointment.DONE, completed_at=now
    )
    nxt = Appointment.objects.filter(doctor=doctor, date=today, status=Appointment.WAITING).order_by("token").first()
    if nxt:
        nxt.status = Appointment.IN_CONSULT
        nxt.called_at = now
        nxt.save(update_fields=["status", "called_at"])
        audit(user, "CALL", nxt.patient.uhid, f"Token {nxt.token}")
    return nxt


def complete_appointment(appt: Appointment, notes: str = "", user=None):
    if appt.status != Appointment.IN_CONSULT:
        raise ServiceError("Only a patient who is in consultation can be marked complete.")
    appt.status = Appointment.DONE
    appt.notes = notes
    appt.completed_at = timezone.now()
    appt.save(update_fields=["status", "notes", "completed_at"])
    audit(user, "COMPLETE", appt.patient.uhid, f"Token {appt.token}")
    return appt


def cancel_appointment(appt: Appointment, user=None):
    if appt.status in (Appointment.DONE, Appointment.CANCELLED):
        raise ServiceError("This visit is already closed.")
    appt.status = Appointment.CANCELLED
    appt.save(update_fields=["status"])
    audit(user, "CANCEL", appt.patient.uhid, f"Token {appt.token}" if appt.token else f"Booking {appt.booking_code}")
    return appt


# --- Beds and admissions -----------------------------------------------------

@transaction.atomic
def admit_patient(patient: Patient, bed: Bed, doctor: Doctor, diagnosis: str, user=None) -> Admission:
    """Allocate a bed. The bed row is locked and re-checked, and the database
    constraint is a final guard, so a bed can never be double-booked."""
    bed = Bed.objects.select_for_update().select_related("ward").get(pk=bed.pk)
    if bed.status != Bed.AVAILABLE:
        raise ServiceError(f"Bed {bed} is not available (currently {bed.get_status_display().lower()}).")
    if Admission.objects.filter(patient=patient, status=Admission.ADMITTED).exists():
        raise ServiceError(f"{patient.full_name} is already admitted.")
    try:
        with transaction.atomic():
            admission = Admission.objects.create(
                patient=patient, bed=bed, doctor=doctor, diagnosis=diagnosis, room_rate=bed.ward.daily_rate
            )
    except IntegrityError as exc:
        raise ServiceError("That bed or patient was just taken by another admission. Please refresh.") from exc
    bed.status = Bed.OCCUPIED
    bed.save(update_fields=["status"])
    audit(user, "ADMIT", patient.uhid, f"Bed {bed}")
    return admission


@transaction.atomic
def discharge_patient(admission: Admission, user=None, summary: str = "") -> Admission:
    admission = Admission.objects.select_for_update().get(pk=admission.pk)
    if admission.status != Admission.ADMITTED:
        raise ServiceError("This patient has already been discharged.")
    admission.status = Admission.DISCHARGED
    admission.discharged_at = timezone.now()
    admission.discharge_summary = summary
    admission.save(update_fields=["status", "discharged_at", "discharge_summary"])
    Bed.objects.filter(pk=admission.bed_id).update(status=Bed.CLEANING)
    audit(user, "DISCHARGE", admission.patient.uhid, f"Bill total {admission.bill_total}")
    return admission


def mark_bed_ready(bed: Bed, user=None):
    if bed.status != Bed.CLEANING:
        raise ServiceError("Only a bed that is being cleaned can be marked ready.")
    bed.status = Bed.AVAILABLE
    bed.save(update_fields=["status"])
    audit(user, "BED_READY", str(bed))
    return bed


def add_charge(admission: Admission, category: str, description: str, amount, user=None) -> Charge:
    if admission.status != Admission.ADMITTED:
        raise ServiceError("Charges can only be added while the patient is admitted.")
    if amount is None or amount <= 0:
        raise ServiceError("Amount must be greater than zero.")
    charge = Charge.objects.create(
        admission=admission, category=category, description=description, amount=amount, added_by=user
    )
    audit(user, "CHARGE", admission.patient.uhid, f"{description}: {amount}")
    return charge


# --- Pre-booked appointments (time slots) ------------------------------------

def available_slots(doctor: Doctor, day):
    """Free slot start times for a doctor on a day, skipping times already past."""
    taken = set(
        Appointment.objects.filter(doctor=doctor, date=day, slot_time__isnull=False)
        .exclude(status=Appointment.CANCELLED)
        .values_list("slot_time", flat=True)
    )
    now = timezone.localtime()
    step = timedelta(minutes=doctor.slot_minutes or 15)
    cursor = datetime.combine(day, doctor.opd_start)
    end = datetime.combine(day, doctor.opd_end)
    slots = []
    while cursor + step <= end:
        t = cursor.time()
        is_past = day == now.date() and t <= now.time()
        if t not in taken and not is_past:
            slots.append(t)
        cursor += step
    return slots


@transaction.atomic
def book_slot(patient: Patient, doctor: Doctor, day, slot_time, reason="", user=None) -> Appointment:
    Doctor.objects.select_for_update().get(pk=doctor.pk)
    today = timezone.localdate()
    if day < today or day > today + timedelta(days=BOOKING_WINDOW_DAYS):
        raise ServiceError(f"Bookings can be made from today up to {BOOKING_WINDOW_DAYS} days ahead.")
    if slot_time not in available_slots(doctor, day):
        raise ServiceError("That time slot is no longer available. Please pick another.")
    if Appointment.objects.filter(patient=patient, doctor=doctor, date=day).exclude(
        status__in=[Appointment.CANCELLED, Appointment.DONE]
    ).exists():
        raise ServiceError(f"{patient.full_name} already has a visit with {doctor} on that day.")
    for _ in range(5):  # retry on the (very unlikely) booking-code collision
        code = Appointment.new_booking_code()
        if not Appointment.objects.filter(booking_code=code).exists():
            break
    appt = Appointment.objects.create(
        patient=patient, doctor=doctor, date=day, slot_time=slot_time, reason=reason,
        status=Appointment.BOOKED, booking_code=code, booked_at=timezone.now(),
    )
    audit(user, "BOOK_SLOT", patient.uhid, f"{day} {slot_time:%H:%M} with {doctor}")
    return appt


@transaction.atomic
def check_in(appt: Appointment, user=None) -> Appointment:
    """Patient has arrived: give them a token and put them in today's queue."""
    Doctor.objects.select_for_update().get(pk=appt.doctor_id)
    appt = Appointment.objects.select_for_update().get(pk=appt.pk)
    if appt.status != Appointment.BOOKED:
        raise ServiceError("This booking has already been checked in or closed.")
    if appt.date != timezone.localdate():
        raise ServiceError(f"This booking is for {appt.date:%d %b %Y}, not today.")
    appt.token = _next_token(appt.doctor, appt.date)
    appt.status = Appointment.WAITING
    appt.created_at = timezone.now()  # queue wait starts at check-in
    appt.save(update_fields=["token", "status", "created_at"])
    audit(user, "CHECK_IN", appt.patient.uhid, f"Token {appt.token}")
    return appt


# --- Payments ------------------------------------------------------------------

@transaction.atomic
def record_payment(admission: Admission, amount, method, reference="", user=None) -> Payment:
    admission = Admission.objects.select_for_update().get(pk=admission.pk)
    if amount is None or amount <= 0:
        raise ServiceError("Payment amount must be greater than zero.")
    if amount > admission.balance_due:
        raise ServiceError(f"Payment is more than the balance due ({inr(admission.balance_due)}).")
    payment = Payment.objects.create(
        admission=admission, amount=amount, method=method, reference=reference, received_by=user
    )
    audit(user, "PAYMENT", admission.patient.uhid, f"{method} {amount}")
    return payment


# --- Pharmacy --------------------------------------------------------------------

def receive_stock(medicine: Medicine, batch_no, expiry_date, quantity, user=None) -> StockBatch:
    if expiry_date <= timezone.localdate():
        raise ServiceError("This batch has already expired and cannot be added to stock.")
    if quantity <= 0:
        raise ServiceError("Quantity must be greater than zero.")
    batch, created = StockBatch.objects.get_or_create(
        medicine=medicine, batch_no=batch_no,
        defaults={"expiry_date": expiry_date, "quantity": quantity, "received_by": user},
    )
    if not created:
        if batch.expiry_date != expiry_date:
            raise ServiceError("A batch with this number already exists with a different expiry date.")
        StockBatch.objects.filter(pk=batch.pk).update(quantity=F("quantity") + quantity)
        batch.refresh_from_db()
    audit(user, "STOCK_IN", medicine.name, f"Batch {batch_no}, +{quantity}")
    return batch


def usable_stock(medicine: Medicine):
    return StockBatch.objects.filter(
        medicine=medicine, expiry_date__gt=timezone.localdate()
    ).aggregate(t=Sum("quantity"))["t"] or 0


@transaction.atomic
def dispense_medicine(admission: Admission, medicine: Medicine, quantity: int, user=None) -> Dispense:
    """Issue medicine to an inpatient, taking stock from the batch that expires
    first (FEFO) and adding the cost to the running bill."""
    if admission.status != Admission.ADMITTED:
        raise ServiceError("Medicines can only be dispensed to admitted patients.")
    if quantity <= 0:
        raise ServiceError("Quantity must be greater than zero.")
    batches = list(
        StockBatch.objects.select_for_update()
        .filter(medicine=medicine, quantity__gt=0, expiry_date__gt=timezone.localdate())
        .order_by("expiry_date", "pk")
    )
    available = sum(b.quantity for b in batches)
    if available < quantity:
        raise ServiceError(f"Only {available} of {medicine.name} in usable stock.")
    remaining = quantity
    for batch in batches:
        take = min(batch.quantity, remaining)
        batch.quantity -= take
        batch.save(update_fields=["quantity"])
        remaining -= take
        if remaining == 0:
            break
    amount = medicine.unit_price * quantity
    charge = Charge.objects.create(
        admission=admission, category="PHARMACY", description=f"{medicine.name} × {quantity}",
        amount=amount, added_by=user,
    )
    dispense = Dispense.objects.create(
        admission=admission, medicine=medicine, quantity=quantity, charge=charge, dispensed_by=user
    )
    audit(user, "DISPENSE", admission.patient.uhid, f"{medicine.name} × {quantity}")
    return dispense


# --- Laboratory -------------------------------------------------------------------

@transaction.atomic
def order_lab_test(patient: Patient, test: LabTest, doctor: Doctor, admission=None, priority="ROUTINE",
                   clinical_notes="", user=None) -> LabOrder:
    if admission is not None and (admission.patient_id != patient.id or admission.status != Admission.ADMITTED):
        admission = None  # only bill tests to the patient's own, active stay
    order = LabOrder.objects.create(
        patient=patient, test=test, ordered_by=doctor, admission=admission, priority=priority,
        clinical_notes=clinical_notes,
    )
    if admission is not None:
        Charge.objects.create(
            admission=admission, category="LAB", description=test.name, amount=test.price, added_by=user
        )
    audit(user, "LAB_ORDER", patient.uhid, test.name)
    return order


def record_lab_result(order: LabOrder, value=None, text="", remarks="", user=None) -> LabOrder:
    if order.status != LabOrder.ORDERED:
        raise ServiceError("This test has already been reported or cancelled.")
    if value is None and not text:
        raise ServiceError("Enter a numeric result or a text result.")
    order.result_value = value
    order.result_text = text
    order.remarks = remarks
    order.status = LabOrder.COMPLETED
    order.resulted_by = user if getattr(user, "is_authenticated", False) else None
    order.resulted_at = timezone.now()
    order.save()
    audit(user, "LAB_RESULT", order.patient.uhid, f"{order.test.name}: {value if value is not None else text}")
    return order
