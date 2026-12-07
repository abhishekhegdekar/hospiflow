"""Pharmacy, lab, bookings, vitals, payments and discharge summaries."""
from datetime import time, timedelta
from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from hospital import roles
from hospital.forms import VitalsForm
from hospital.models import Appointment, Bed, Charge, LabOrder, LabTest, Medicine, StockBatch, Vitals
from hospital.services import (
    ServiceError, admit_patient, available_slots, book_slot, check_in, discharge_patient, dispense_medicine,
    order_lab_test, receive_stock, record_lab_result, record_payment,
)

from .factories import PASSWORD, make_bed, make_doctor, make_patient, make_user


def make_medicine(name="Paracetamol 500mg", price="2"):
    return Medicine.objects.create(name=name, form="TABLET", unit_price=Decimal(price), reorder_level=10)


class PharmacyTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.med = make_medicine()
        self.admission = admit_patient(make_patient(), make_bed(), make_doctor(), "Fever")

    def batch(self, no, days, qty):
        return StockBatch.objects.create(medicine=self.med, batch_no=no, expiry_date=self.today + timedelta(days=days), quantity=qty)

    def test_dispense_takes_from_earliest_expiry_first_and_bills(self):
        late, early = self.batch("LATE", 300, 50), self.batch("EARLY", 30, 5)
        d = dispense_medicine(self.admission, self.med, 8)
        early.refresh_from_db(); late.refresh_from_db()
        self.assertEqual((early.quantity, late.quantity), (0, 47))
        self.assertEqual(d.charge.amount, Decimal("16"))
        self.assertEqual(d.charge.category, "PHARMACY")

    def test_expired_stock_is_never_dispensed(self):
        self.batch("OLD", -1, 100)
        with self.assertRaises(ServiceError):
            dispense_medicine(self.admission, self.med, 1)

    def test_cannot_dispense_more_than_stock(self):
        self.batch("A", 100, 3)
        with self.assertRaises(ServiceError):
            dispense_medicine(self.admission, self.med, 4)
        self.assertFalse(Charge.objects.filter(category="PHARMACY").exists())

    def test_receiving_expired_batch_is_rejected(self):
        with self.assertRaises(ServiceError):
            receive_stock(self.med, "B1", self.today, 10)

    def test_receiving_same_batch_adds_quantity(self):
        expiry = self.today + timedelta(days=200)
        receive_stock(self.med, "B1", expiry, 10)
        batch = receive_stock(self.med, "B1", expiry, 5)
        self.assertEqual(batch.quantity, 15)


class LabTests(TestCase):
    def setUp(self):
        self.doctor = make_doctor()
        self.patient = make_patient()
        self.test = LabTest.objects.create(name="Haemoglobin", code="HB", price=Decimal("150"), unit="g/dL",
                                           ref_low=Decimal("12"), ref_high=Decimal("16"))

    def test_flags(self):
        order = order_lab_test(self.patient, self.test, self.doctor)
        record_lab_result(order, Decimal("9.5"))
        self.assertEqual(order.flag, "LOW")
        order2 = order_lab_test(self.patient, self.test, self.doctor)
        record_lab_result(order2, Decimal("13"))
        self.assertEqual(order2.flag, "NORMAL")

    def test_order_for_inpatient_is_billed(self):
        adm = admit_patient(self.patient, make_bed(), self.doctor, "Anaemia")
        order_lab_test(self.patient, self.test, self.doctor, adm)
        self.assertTrue(Charge.objects.filter(admission=adm, category="LAB", amount=Decimal("150")).exists())

    def test_result_cannot_be_entered_twice(self):
        order = order_lab_test(self.patient, self.test, self.doctor)
        record_lab_result(order, Decimal("13"))
        with self.assertRaises(ServiceError):
            record_lab_result(order, Decimal("14"))


class BookingTests(TestCase):
    def setUp(self):
        self.doctor = make_doctor()
        self.doctor.opd_start, self.doctor.opd_end, self.doctor.slot_minutes = time(9), time(10), 15
        self.doctor.save()
        self.p1 = make_patient("Asha Patil", "9876543210")
        self.p2 = make_patient("Ravi Shah", "9876543211")
        self.tomorrow = timezone.localdate() + timedelta(days=1)

    def test_slots_follow_doctor_hours(self):
        self.assertEqual(available_slots(self.doctor, self.tomorrow), [time(9), time(9, 15), time(9, 30), time(9, 45)])

    def test_booked_slot_disappears_and_cannot_be_double_booked(self):
        book_slot(self.p1, self.doctor, self.tomorrow, time(9, 15))
        self.assertNotIn(time(9, 15), available_slots(self.doctor, self.tomorrow))
        with self.assertRaises(ServiceError):
            book_slot(self.p2, self.doctor, self.tomorrow, time(9, 15))

    def test_cannot_book_in_the_past_or_too_far_ahead(self):
        with self.assertRaises(ServiceError):
            book_slot(self.p1, self.doctor, timezone.localdate() - timedelta(days=1), time(9))
        with self.assertRaises(ServiceError):
            book_slot(self.p1, self.doctor, timezone.localdate() + timedelta(days=60), time(9))

    def test_check_in_only_on_the_day_and_issues_token(self):
        appt = book_slot(self.p1, self.doctor, self.tomorrow, time(9))
        self.assertEqual(len(appt.booking_code), 8)
        with self.assertRaises(ServiceError):
            check_in(appt)
        Appointment.objects.filter(pk=appt.pk).update(date=timezone.localdate())
        appt.refresh_from_db()
        appt = check_in(appt)
        self.assertEqual((appt.status, appt.token), (Appointment.WAITING, 1))
        with self.assertRaises(ServiceError):
            check_in(appt)

    def test_missed_booking_counts_as_no_show(self):
        appt = book_slot(self.p1, self.doctor, self.tomorrow, time(9))
        Appointment.objects.filter(pk=appt.pk).update(date=timezone.localdate() - timedelta(days=2))
        appt.refresh_from_db()
        self.assertTrue(appt.is_no_show)


class BillingTests(TestCase):
    def setUp(self):
        self.adm = admit_patient(make_patient(), make_bed(), make_doctor(), "Fever")  # ₹1,500 room, 1 day

    def test_payment_reduces_balance_and_cannot_overpay(self):
        record_payment(self.adm, Decimal("1000"), "UPI")
        self.assertEqual(self.adm.balance_due, Decimal("500"))
        with self.assertRaises(ServiceError):
            record_payment(self.adm, Decimal("501"), "CASH")
        record_payment(self.adm, Decimal("500"), "CASH")
        self.assertEqual(self.adm.balance_due, Decimal("0"))

    def test_discharge_saves_summary(self):
        discharge_patient(self.adm, summary="Stable. Review after 7 days.")
        self.adm.refresh_from_db()
        self.assertEqual(self.adm.discharge_summary, "Stable. Review after 7 days.")
        self.assertEqual(Bed.objects.get(pk=self.adm.bed_id).status, Bed.CLEANING)


class VitalsTests(TestCase):
    def test_alerts_and_validation(self):
        v = Vitals(bp_systolic=150, bp_diastolic=95, pulse=80, temperature=Decimal("101.2"), spo2=92)
        self.assertEqual(v.alerts, ["BP", "Fever", "SpO₂"])
        self.assertFalse(VitalsForm({"spo2": 140}).is_valid())
        self.assertFalse(VitalsForm({}).is_valid())
        self.assertFalse(VitalsForm({"bp_systolic": 120}).is_valid())  # needs both BP numbers
        self.assertTrue(VitalsForm({"bp_systolic": 120, "bp_diastolic": 80, "spo2": 98}).is_valid())


@override_settings(DEMO_MODE=False)
class NewRoleAccessTests(TestCase):
    def setUp(self):
        make_user("labby", roles.LAB)
        make_user("pharma", roles.PHARMACY)
        make_user("desk", roles.RECEPTION)

    def test_roles_land_on_their_screens(self):
        for user, target in [("labby", "lab_worklist"), ("pharma", "pharmacy")]:
            self.client.login(username=user, password=PASSWORD)
            self.assertRedirects(self.client.get(reverse("home")), reverse(target), fetch_redirect_response=False)

    def test_lab_cannot_see_pharmacy_and_reception_cannot_see_lab_worklist(self):
        self.client.login(username="labby", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("pharmacy")).status_code, 403)
        self.client.login(username="desk", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("lab_worklist")).status_code, 403)

    def test_booking_slip_has_qr_and_checkin_page_works(self):
        doctor = make_doctor()
        appt = book_slot(make_patient(), doctor, timezone.localdate() + timedelta(days=1), available_slots(
            doctor, timezone.localdate() + timedelta(days=1))[0])
        self.client.login(username="desk", password=PASSWORD)
        slip = self.client.get(reverse("booking_detail", args=[appt.pk]))
        self.assertContains(slip, "<svg")
        self.assertContains(slip, appt.booking_code)
        page = self.client.get(reverse("booking_checkin", args=[appt.booking_code.lower()]))
        self.assertContains(page, "Check-in opens on that day")

    def test_slot_api_returns_json(self):
        doctor = make_doctor()
        self.client.login(username="desk", password=PASSWORD)
        day = timezone.localdate() + timedelta(days=1)
        data = self.client.get(reverse("slot_options"), {"doctor": doctor.pk, "date": day.isoformat()}).json()
        self.assertEqual(data["slots"][0]["value"], "09:00")
