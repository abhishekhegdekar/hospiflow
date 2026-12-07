from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from hospital.models import Admission, Appointment, AuditLog, Bed
from hospital.services import (
    ServiceError, add_charge, admit_patient, book_appointment, call_next, complete_appointment,
    discharge_patient, mark_bed_ready,
)

from .factories import make_bed, make_doctor, make_patient


class PatientTests(TestCase):
    def test_uhid_is_generated_from_id(self):
        p = make_patient()
        self.assertEqual(p.uhid, f"HF{p.pk:06d}")


class OpdQueueTests(TestCase):
    def setUp(self):
        self.doctor = make_doctor()
        self.p1 = make_patient("Asha Patil", "9876543210")
        self.p2 = make_patient("Ravi Shah", "9876543211")

    def test_tokens_are_sequential_per_doctor(self):
        a1 = book_appointment(self.p1, self.doctor)
        a2 = book_appointment(self.p2, self.doctor)
        self.assertEqual((a1.token, a2.token), (1, 2))

    def test_tokens_restart_for_another_doctor(self):
        book_appointment(self.p1, self.doctor)
        other = make_doctor("doc2")
        self.assertEqual(book_appointment(self.p2, other).token, 1)

    def test_patient_cannot_hold_two_active_tokens_with_same_doctor(self):
        book_appointment(self.p1, self.doctor)
        with self.assertRaises(ServiceError):
            book_appointment(self.p1, self.doctor)

    def test_call_next_takes_lowest_waiting_token_and_closes_current(self):
        a1 = book_appointment(self.p1, self.doctor)
        a2 = book_appointment(self.p2, self.doctor)
        self.assertEqual(call_next(self.doctor).pk, a1.pk)
        self.assertEqual(call_next(self.doctor).pk, a2.pk)
        a1.refresh_from_db()
        self.assertEqual(a1.status, Appointment.DONE)
        self.assertIsNotNone(a1.completed_at)

    def test_call_next_with_empty_queue_returns_none(self):
        self.assertIsNone(call_next(self.doctor))

    def test_complete_requires_in_consultation(self):
        appt = book_appointment(self.p1, self.doctor)
        with self.assertRaises(ServiceError):
            complete_appointment(appt)
        call_next(self.doctor)
        appt.refresh_from_db()
        complete_appointment(appt, "Paracetamol 500mg")
        self.assertEqual(appt.status, Appointment.DONE)
        self.assertEqual(appt.notes, "Paracetamol 500mg")


class BedAndBillingTests(TestCase):
    def setUp(self):
        self.doctor = make_doctor()
        self.patient = make_patient()
        self.bed = make_bed()

    def test_admission_occupies_bed_and_records_rate(self):
        adm = admit_patient(self.patient, self.bed, self.doctor, "Dengue")
        self.bed.refresh_from_db()
        self.assertEqual(self.bed.status, Bed.OCCUPIED)
        self.assertEqual(adm.room_rate, Decimal("1500"))
        self.assertTrue(AuditLog.objects.filter(action="ADMIT").exists())

    def test_bed_cannot_be_double_booked(self):
        admit_patient(self.patient, self.bed, self.doctor, "Dengue")
        with self.assertRaises(ServiceError):
            admit_patient(make_patient("Ravi Shah", "9876543211"), self.bed, self.doctor, "Typhoid")

    def test_patient_cannot_be_admitted_twice(self):
        admit_patient(self.patient, self.bed, self.doctor, "Dengue")
        with self.assertRaises(ServiceError):
            admit_patient(self.patient, make_bed("GA-02"), self.doctor, "Dengue")

    def test_bill_is_room_rent_plus_charges(self):
        adm = admit_patient(self.patient, self.bed, self.doctor, "Dengue")
        adm.admitted_at = timezone.now() - timedelta(days=3)
        adm.save()
        add_charge(adm, "LAB", "CBC", Decimal("450"))
        add_charge(adm, "PHARMACY", "IV fluids", Decimal("650"))
        self.assertEqual(adm.days_stayed, 3)
        self.assertEqual(adm.bill_total, Decimal("1500") * 3 + Decimal("1100"))

    def test_same_day_stay_is_billed_as_one_day(self):
        adm = admit_patient(self.patient, self.bed, self.doctor, "Observation")
        self.assertEqual(adm.days_stayed, 1)

    def test_charge_must_be_positive(self):
        adm = admit_patient(self.patient, self.bed, self.doctor, "Dengue")
        with self.assertRaises(ServiceError):
            add_charge(adm, "LAB", "Bad", Decimal("0"))

    def test_discharge_frees_bed_for_cleaning_and_blocks_new_charges(self):
        adm = admit_patient(self.patient, self.bed, self.doctor, "Dengue")
        discharge_patient(adm)
        adm.refresh_from_db()
        self.bed.refresh_from_db()
        self.assertEqual(adm.status, Admission.DISCHARGED)
        self.assertEqual(self.bed.status, Bed.CLEANING)
        with self.assertRaises(ServiceError):
            add_charge(adm, "LAB", "CBC", Decimal("450"))
        with self.assertRaises(ServiceError):
            discharge_patient(adm)

    def test_cleaned_bed_can_be_reused(self):
        adm = admit_patient(self.patient, self.bed, self.doctor, "Dengue")
        discharge_patient(adm)
        self.bed.refresh_from_db()
        mark_bed_ready(self.bed)
        admit_patient(make_patient("Ravi Shah", "9876543211"), self.bed, self.doctor, "Typhoid")
        self.bed.refresh_from_db()
        self.assertEqual(self.bed.status, Bed.OCCUPIED)
