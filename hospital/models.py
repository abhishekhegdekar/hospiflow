import secrets
from datetime import time
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models.functions import Coalesce
from django.utils import timezone


class Department(models.Model):
    name = models.CharField(max_length=80, unique=True)
    consultation_fee = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("500"))

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Doctor(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="doctor")
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="doctors")
    specialization = models.CharField(max_length=120)
    room = models.CharField(max_length=20)
    # OPD hours used to generate bookable time slots.
    opd_start = models.TimeField(default=time(9, 0))
    opd_end = models.TimeField(default=time(13, 0))
    slot_minutes = models.PositiveSmallIntegerField(default=15)

    class Meta:
        ordering = ["user__first_name"]

    def __str__(self):
        return f"Dr. {self.user.get_full_name() or self.user.username}"


class Patient(models.Model):
    GENDERS = [("M", "Male"), ("F", "Female"), ("O", "Other")]
    BLOOD_GROUPS = [(b, b) for b in ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]]

    uhid = models.CharField("UHID", max_length=12, unique=True, editable=False)
    full_name = models.CharField(max_length=120)
    date_of_birth = models.DateField()
    gender = models.CharField(max_length=1, choices=GENDERS)
    phone = models.CharField(max_length=15)
    blood_group = models.CharField(max_length=3, choices=BLOOD_GROUPS, blank=True)
    address = models.TextField(blank=True)
    emergency_contact = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["phone"]), models.Index(fields=["full_name"])]

    def save(self, *args, **kwargs):
        # UHID (Unique Health ID) is assigned once from the primary key.
        super().save(*args, **kwargs)
        if not self.uhid:
            self.uhid = f"HF{self.pk:06d}"
            super().save(update_fields=["uhid"])

    @property
    def age(self):
        today = timezone.localdate()
        dob = self.date_of_birth
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

    @property
    def age_display(self):
        """"34 yrs", or months for babies under one year."""
        if self.age >= 1:
            return f"{self.age} yrs"
        today = timezone.localdate()
        months = (today.year - self.date_of_birth.year) * 12 + today.month - self.date_of_birth.month
        return f"{max(months, 0)} mo"

    def __str__(self):
        return f"{self.full_name} ({self.uhid})"


class Appointment(models.Model):
    """An OPD visit. Each doctor has a daily token sequence starting at 1."""

    BOOKED, WAITING, IN_CONSULT, DONE, CANCELLED = "BOOKED", "WAITING", "IN_CONSULT", "DONE", "CANCELLED"
    STATUSES = [
        (BOOKED, "Booked"), (WAITING, "Waiting"), (IN_CONSULT, "In consultation"),
        (DONE, "Completed"), (CANCELLED, "Cancelled"),
    ]

    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="appointments")
    doctor = models.ForeignKey(Doctor, on_delete=models.PROTECT, related_name="appointments")
    date = models.DateField(default=timezone.localdate)
    # Walk-ins get a token at once; pre-booked visits get one when they check in.
    token = models.PositiveIntegerField(null=True, blank=True)
    slot_time = models.TimeField(null=True, blank=True)
    booking_code = models.CharField(max_length=10, unique=True, null=True, blank=True, editable=False)
    booked_at = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=12, choices=STATUSES, default=WAITING)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    called_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["date", "token"]
        indexes = [models.Index(fields=["date", "status"], name="appt_date_status_idx")]
        constraints = [
            models.UniqueConstraint(fields=["doctor", "date", "token"], name="unique_token_per_doctor_day"),
            models.UniqueConstraint(
                fields=["doctor", "date", "slot_time"],
                condition=models.Q(slot_time__isnull=False) & ~models.Q(status="CANCELLED"),
                name="unique_active_slot",
            ),
        ]

    @staticmethod
    def new_booking_code():
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I to avoid misreading
        return "".join(secrets.choice(alphabet) for _ in range(8))

    @property
    def is_no_show(self):
        return self.status == self.BOOKED and self.date < timezone.localdate()

    @property
    def wait_minutes(self):
        if self.called_at:
            return round((self.called_at - self.created_at).total_seconds() / 60)
        return None

    def __str__(self):
        label = f"Token {self.token}" if self.token else f"Booking {self.booking_code}"
        return f"{label} - {self.patient.full_name} with {self.doctor}"


class Ward(models.Model):
    TYPES = [("GENERAL", "General"), ("SEMI", "Semi-private"), ("PRIVATE", "Private"), ("ICU", "ICU")]
    name = models.CharField(max_length=60, unique=True)
    ward_type = models.CharField(max_length=10, choices=TYPES)
    daily_rate = models.DecimalField(max_digits=8, decimal_places=2)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Bed(models.Model):
    AVAILABLE, OCCUPIED, CLEANING = "AVAILABLE", "OCCUPIED", "CLEANING"
    STATUSES = [(AVAILABLE, "Available"), (OCCUPIED, "Occupied"), (CLEANING, "Cleaning")]

    ward = models.ForeignKey(Ward, on_delete=models.CASCADE, related_name="beds")
    number = models.CharField(max_length=10)
    status = models.CharField(max_length=10, choices=STATUSES, default=AVAILABLE)

    class Meta:
        ordering = ["ward__name", "number"]
        constraints = [models.UniqueConstraint(fields=["ward", "number"], name="unique_bed_in_ward")]

    def __str__(self):
        return f"{self.ward.name} / {self.number}"


class AdmissionQuerySet(models.QuerySet):
    def with_totals(self):
        """Pre-compute each admission's extra charges in the same query,
        so list pages don't run one query per row (the N+1 problem)."""
        return self.annotate(
            charges_sum=Coalesce(
                models.Sum("charges__amount"), models.Value(Decimal("0")), output_field=models.DecimalField()
            )
        ).annotate(
            payments_sum=Coalesce(
                models.Subquery(
                    Payment.objects.filter(admission=models.OuterRef("pk"))
                    .values("admission").annotate(t=models.Sum("amount")).values("t")[:1]
                ),
                models.Value(Decimal("0")), output_field=models.DecimalField(),
            )
        ).order_by("-admitted_at")  # GROUP BY queries drop the default ordering


class Admission(models.Model):
    ADMITTED, DISCHARGED = "ADMITTED", "DISCHARGED"
    STATUSES = [(ADMITTED, "Admitted"), (DISCHARGED, "Discharged")]

    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="admissions")
    bed = models.ForeignKey(Bed, on_delete=models.PROTECT, related_name="admissions")
    doctor = models.ForeignKey(Doctor, on_delete=models.PROTECT, related_name="admissions")
    diagnosis = models.CharField(max_length=200)
    status = models.CharField(max_length=10, choices=STATUSES, default=ADMITTED)
    admitted_at = models.DateTimeField(default=timezone.now)
    discharged_at = models.DateTimeField(null=True, blank=True)
    room_rate = models.DecimalField(max_digits=8, decimal_places=2)
    discharge_summary = models.TextField(blank=True)

    objects = AdmissionQuerySet.as_manager()

    class Meta:
        ordering = ["-admitted_at"]
        indexes = [models.Index(fields=["status", "-admitted_at"], name="adm_status_admitted_idx")]
        constraints = [
            # Database-level guarantee: a bed can hold only one active admission.
            models.UniqueConstraint(fields=["bed"], condition=models.Q(status="ADMITTED"), name="one_active_admission_per_bed"),
            models.UniqueConstraint(fields=["patient"], condition=models.Q(status="ADMITTED"), name="one_active_admission_per_patient"),
        ]

    @property
    def days_stayed(self):
        end = self.discharged_at or timezone.now()
        days = (timezone.localtime(end).date() - timezone.localtime(self.admitted_at).date()).days
        return max(days, 1)

    @property
    def charges_total(self):
        if hasattr(self, "charges_sum"):
            return self.charges_sum
        return self.charges.aggregate(t=models.Sum("amount"))["t"] or Decimal("0")

    @property
    def room_charges(self):
        return self.room_rate * self.days_stayed

    @property
    def bill_total(self):
        return self.room_charges + self.charges_total

    @property
    def paid_total(self):
        if hasattr(self, "payments_sum"):
            return self.payments_sum
        return self.payments.aggregate(t=models.Sum("amount"))["t"] or Decimal("0")

    @property
    def balance_due(self):
        return max(self.bill_total - self.paid_total, Decimal("0"))

    def __str__(self):
        return f"{self.patient.full_name} in {self.bed}"


class Charge(models.Model):
    """A line item added to an admission's running bill during the stay."""

    CATEGORIES = [("LAB", "Lab test"), ("PHARMACY", "Pharmacy"), ("PROCEDURE", "Procedure"), ("CONSULT", "Consultation"), ("OTHER", "Other")]

    admission = models.ForeignKey(Admission, on_delete=models.CASCADE, related_name="charges")
    category = models.CharField(max_length=10, choices=CATEGORIES)
    description = models.CharField(max_length=160)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    added_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["created_at"], name="charge_created_idx")]

    def __str__(self):
        return f"{self.description}: {self.amount}"


class AuditLog(models.Model):
    """Who did what to which record, for patient-data accountability."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=40)
    target = models.CharField(max_length=120)
    detail = models.CharField(max_length=255, blank=True)
    timestamp = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-timestamp"]
        indexes = [models.Index(fields=["-timestamp"], name="audit_time_idx")]

    def __str__(self):
        return f"{self.timestamp:%Y-%m-%d %H:%M} {self.user} {self.action} {self.target}"


class Payment(models.Model):
    METHODS = [("CASH", "Cash"), ("UPI", "UPI"), ("CARD", "Card"), ("INSURANCE", "Insurance / TPA")]

    admission = models.ForeignKey(Admission, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(max_length=10, choices=METHODS)
    reference = models.CharField("Reference no.", max_length=60, blank=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.get_method_display()} {self.amount}"


# --- Pharmacy -----------------------------------------------------------------

class Medicine(models.Model):
    FORMS = [("TABLET", "Tablet"), ("CAPSULE", "Capsule"), ("SYRUP", "Syrup"), ("INJECTION", "Injection"),
             ("DROPS", "Drops"), ("OINTMENT", "Ointment"), ("IV", "IV fluid"), ("SACHET", "Sachet")]

    name = models.CharField(max_length=120, unique=True)
    generic_name = models.CharField(max_length=120, blank=True)
    form = models.CharField(max_length=10, choices=FORMS)
    unit_price = models.DecimalField(max_digits=8, decimal_places=2)
    reorder_level = models.PositiveIntegerField(default=50, help_text="Alert when stock falls to this level.")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.get_form_display()})"


class StockBatch(models.Model):
    medicine = models.ForeignKey(Medicine, on_delete=models.CASCADE, related_name="batches")
    batch_no = models.CharField(max_length=40)
    expiry_date = models.DateField()
    quantity = models.PositiveIntegerField()
    received_at = models.DateTimeField(default=timezone.now)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["expiry_date"]
        indexes = [models.Index(fields=["expiry_date"], name="batch_expiry_idx")]
        constraints = [models.UniqueConstraint(fields=["medicine", "batch_no"], name="unique_batch_per_medicine")]

    @property
    def is_expired(self):
        return self.expiry_date <= timezone.localdate()

    def __str__(self):
        return f"{self.medicine.name} batch {self.batch_no}"


class Dispense(models.Model):
    admission = models.ForeignKey(Admission, on_delete=models.PROTECT, related_name="dispenses")
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT, related_name="dispenses")
    quantity = models.PositiveIntegerField()
    charge = models.OneToOneField(Charge, on_delete=models.PROTECT, related_name="dispense")
    dispensed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]


# --- Laboratory ---------------------------------------------------------------

class LabTest(models.Model):
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=20, unique=True)
    price = models.DecimalField(max_digits=8, decimal_places=2)
    unit = models.CharField(max_length=30, blank=True)
    ref_low = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    ref_high = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    sample = models.CharField(max_length=30, default="Blood")

    class Meta:
        ordering = ["name"]

    @property
    def reference_range(self):
        if self.ref_low is not None and self.ref_high is not None:
            return f"{self.ref_low:g} – {self.ref_high:g} {self.unit}".strip()
        return "–"

    def __str__(self):
        return self.name


class LabOrder(models.Model):
    ORDERED, COMPLETED, CANCELLED = "ORDERED", "COMPLETED", "CANCELLED"
    STATUSES = [(ORDERED, "Pending"), (COMPLETED, "Completed"), (CANCELLED, "Cancelled")]
    PRIORITIES = [("ROUTINE", "Routine"), ("URGENT", "Urgent")]

    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="lab_orders")
    test = models.ForeignKey(LabTest, on_delete=models.PROTECT, related_name="orders")
    ordered_by = models.ForeignKey(Doctor, on_delete=models.PROTECT, related_name="lab_orders")
    admission = models.ForeignKey(Admission, null=True, blank=True, on_delete=models.PROTECT, related_name="lab_orders")
    priority = models.CharField(max_length=8, choices=PRIORITIES, default="ROUTINE")
    clinical_notes = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=10, choices=STATUSES, default=ORDERED)
    result_value = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    result_text = models.CharField("Result (text)", max_length=200, blank=True)
    remarks = models.CharField(max_length=200, blank=True)
    resulted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    ordered_at = models.DateTimeField(default=timezone.now)
    resulted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-ordered_at"]
        indexes = [models.Index(fields=["status", "-ordered_at"], name="lab_status_ordered_idx")]

    @property
    def flag(self):
        """HIGH / LOW / NORMAL against the test's reference range."""
        v, t = self.result_value, self.test
        if v is None or t.ref_low is None or t.ref_high is None:
            return ""
        if v < t.ref_low:
            return "LOW"
        if v > t.ref_high:
            return "HIGH"
        return "NORMAL"

    @property
    def turnaround_minutes(self):
        if self.resulted_at:
            return round((self.resulted_at - self.ordered_at).total_seconds() / 60)
        return None

    def __str__(self):
        return f"{self.test.name} for {self.patient.full_name}"


# --- Vitals -------------------------------------------------------------------

class Vitals(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="vitals")
    bp_systolic = models.PositiveSmallIntegerField("BP systolic (mmHg)", null=True, blank=True)
    bp_diastolic = models.PositiveSmallIntegerField("BP diastolic (mmHg)", null=True, blank=True)
    pulse = models.PositiveSmallIntegerField("Pulse (bpm)", null=True, blank=True)
    temperature = models.DecimalField("Temperature (°F)", max_digits=4, decimal_places=1, null=True, blank=True)
    spo2 = models.PositiveSmallIntegerField("SpO₂ (%)", null=True, blank=True)
    weight = models.DecimalField("Weight (kg)", max_digits=5, decimal_places=1, null=True, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    recorded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-recorded_at"]
        verbose_name_plural = "vitals"

    @property
    def alerts(self):
        """Simple warning signs a nurse or doctor should not miss."""
        out = []
        if self.bp_systolic and (self.bp_systolic >= 140 or self.bp_systolic < 90):
            out.append("BP")
        if self.pulse and (self.pulse > 100 or self.pulse < 50):
            out.append("Pulse")
        if self.temperature and self.temperature >= Decimal("100.4"):
            out.append("Fever")
        if self.spo2 and self.spo2 < 94:
            out.append("SpO₂")
        return out

    @property
    def bp(self):
        if self.bp_systolic and self.bp_diastolic:
            return f"{self.bp_systolic}/{self.bp_diastolic}"
        return "–"
