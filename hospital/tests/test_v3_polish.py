"""Waiting-room feed, booking slip states, theme and search UI, and query budgets."""
from datetime import time, timedelta

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from hospital import roles
from hospital.models import Appointment
from hospital.services import book_appointment, call_next

from .factories import PASSWORD, make_doctor, make_patient, make_user


class DisplayFeedTests(TestCase):
    def test_feed_shows_now_serving_and_next_tokens_in_few_queries(self):
        doc = make_doctor()
        for i in range(4):
            book_appointment(make_patient(f"P{i}", f"98765432{i:02d}"), doc)
        call_next(doc)  # token 1 goes in; 2, 3 and 4 wait
        with CaptureQueriesContext(connection) as q:
            data = self.client.get(reverse("display_data")).json()
        row = data["rows"][0]
        self.assertEqual((row["now_serving"], row["waiting"], row["next"]), (1, 3, [2, 3, 4]))
        self.assertLessEqual(len(q.captured_queries), 4)  # stays flat however many doctors there are
        self.assertNotIn("P1", str(data))  # never shows patient names


class BookingSlipStateTests(TestCase):
    def setUp(self):
        make_user("desk", roles.RECEPTION)
        self.client.login(username="desk", password=PASSWORD)
        self.doc = make_doctor()

    def booking(self, day, status=Appointment.BOOKED):
        return Appointment.objects.create(
            patient=make_patient(), doctor=self.doc, date=day, slot_time=time(10, 0), status=status,
            booking_code=Appointment.new_booking_code(), booked_at=timezone.now())

    def test_upcoming_booking_has_qr_and_print(self):
        appt = self.booking(timezone.localdate() + timedelta(days=2))
        html = self.client.get(reverse("booking_detail", args=[appt.pk])).content.decode()
        self.assertIn("Appointment confirmed", html)
        self.assertIn("<svg", html)

    def test_missed_booking_hides_qr(self):
        appt = self.booking(timezone.localdate() - timedelta(days=2))
        html = self.client.get(reverse("booking_detail", args=[appt.pk])).content.decode()
        self.assertIn("Missed appointment", html)
        self.assertNotIn("<svg", html)
        self.assertNotIn("data-print", html)


class ShellUiTests(TestCase):
    def test_theme_toggle_and_patient_search_for_clinical_staff(self):
        make_user("desk", roles.RECEPTION)
        self.client.login(username="desk", password=PASSWORD)
        html = self.client.get(reverse("opd_queue")).content.decode()
        self.assertIn("data-theme-toggle", html)
        self.assertIn("data-global-search", html)
        self.assertIn("js/theme.js", html)

    def test_lab_staff_get_no_patient_search(self):
        make_user("labtech", roles.LAB)
        self.client.login(username="labtech", password=PASSWORD)
        html = self.client.get(reverse("lab_worklist")).content.decode()
        self.assertIn("data-theme-toggle", html)
        self.assertNotIn("data-global-search", html)


class QueryBudgetTests(TestCase):
    def test_dashboard_query_count_is_bounded(self):
        make_user("boss", roles.ADMIN)
        self.client.login(username="boss", password=PASSWORD)
        with CaptureQueriesContext(connection) as q:
            self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)
        self.assertLess(len(q.captured_queries), 35)
