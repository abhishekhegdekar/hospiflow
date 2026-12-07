from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from hospital import roles
from hospital.exports import safe_cell
from hospital.models import Appointment, AuditLog, Patient
from hospital.templatetags.hospiflow import inr, mask_phone

from .factories import PASSWORD, make_doctor, make_patient, make_user


@override_settings(DEMO_MODE=False)
class AccessControlTests(TestCase):
    def setUp(self):
        self.admin = make_user("boss", roles.ADMIN)
        self.reception = make_user("desk", roles.RECEPTION)
        self.doctor = make_doctor("drx")
        self.patient = make_patient()

    def login(self, username):
        self.client.login(username=username, password=PASSWORD)

    def test_anonymous_users_are_sent_to_login(self):
        response = self.client.get(reverse("patient_list"))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('patient_list')}")

    def test_each_role_lands_on_its_home_screen(self):
        for username, target in [("boss", "dashboard"), ("desk", "opd_queue"), ("drx", "my_queue")]:
            self.login(username)
            self.assertRedirects(self.client.get(reverse("home")), reverse(target), fetch_redirect_response=False)

    def test_doctor_cannot_export_or_register_patients(self):
        self.login("drx")
        self.assertEqual(self.client.get(reverse("patient_export")).status_code, 403)
        self.assertEqual(self.client.get(reverse("patient_create")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 403)

    def test_reception_cannot_see_audit_log_or_dashboard(self):
        self.login("desk")
        self.assertEqual(self.client.get(reverse("audit_log")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 403)

    def test_admin_pages_render(self):
        self.login("boss")
        for name in ["dashboard", "patient_list", "opd_queue", "bed_board", "admission_list", "audit_log", "privacy"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_viewing_a_patient_is_audited(self):
        self.login("desk")
        self.client.get(reverse("patient_detail", args=[self.patient.pk]))
        self.assertTrue(AuditLog.objects.filter(action="VIEW", target=self.patient.uhid).exists())

    def test_patient_pages_are_not_cached_and_have_csp(self):
        self.login("desk")
        response = self.client.get(reverse("patient_detail", args=[self.patient.pk]))
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertIn("script-src 'self'", response["Content-Security-Policy"])

    def test_public_display_never_shows_patient_names(self):
        Appointment.objects.create(patient=self.patient, doctor=self.doctor, token=1)
        response = self.client.get(reverse("display_data"))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(self.patient.full_name, response.content.decode())

    def test_api_requires_login_and_hides_phone(self):
        self.assertEqual(self.client.get(reverse("api_patients")).status_code, 403)
        self.login("drx")
        body = self.client.get(reverse("api_patients")).content.decode()
        self.assertIn(self.patient.uhid, body)
        self.assertNotIn(self.patient.phone, body)


@override_settings(DEMO_MODE=False)
class PatientFlowTests(TestCase):
    def setUp(self):
        make_user("desk", roles.RECEPTION)
        self.client.login(username="desk", password=PASSWORD)
        self.data = {"full_name": "  Meera   Iyer ", "date_of_birth": "1985-06-15", "gender": "F",
                     "phone": "+91 98200-12345", "blood_group": "O+", "address": "", "emergency_contact": ""}

    def test_register_normalises_name_and_phone(self):
        response = self.client.post(reverse("patient_create"), self.data)
        p = Patient.objects.get()
        self.assertRedirects(response, reverse("patient_detail", args=[p.pk]))
        self.assertEqual((p.full_name, p.phone), ("Meera Iyer", "9820012345"))

    def test_invalid_phone_is_rejected(self):
        self.data["phone"] = "12345"
        response = self.client.post(reverse("patient_create"), self.data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Patient.objects.exists())

    def test_future_birth_date_is_rejected(self):
        self.data["date_of_birth"] = "2999-01-01"
        self.client.post(reverse("patient_create"), self.data)
        self.assertFalse(Patient.objects.exists())

    def test_duplicate_warning_then_confirm(self):
        self.client.post(reverse("patient_create"), self.data)
        response = self.client.post(reverse("patient_create"), self.data)
        self.assertContains(response, "Possible duplicate")
        self.assertEqual(Patient.objects.count(), 1)
        self.client.post(reverse("patient_create"), {**self.data, "confirm_duplicate": "1"})
        self.assertEqual(Patient.objects.count(), 2)

    def test_csv_export_neutralises_formulas(self):
        make_patient(name="=HYPERLINK(\"http://evil\")")
        body = self.client.get(reverse("patient_export")).content.decode("utf-8-sig")
        self.assertIn("'=HYPERLINK", body)


@override_settings(DEMO_MODE=False, LOGIN_MAX_ATTEMPTS=3)
class LoginLockoutTests(TestCase):
    def setUp(self):
        cache.clear()
        make_user("desk", roles.RECEPTION)

    def test_lockout_after_repeated_failures(self):
        for _ in range(3):
            self.client.post(reverse("login"), {"username": "desk", "password": "wrong"})
        self.client.post(reverse("login"), {"username": "desk", "password": PASSWORD})
        self.assertNotIn("_auth_user_id", self.client.session)


class HelperTests(TestCase):
    def test_mask_phone(self):
        self.assertEqual(mask_phone("9876543210"), "98XXXXXX10")

    def test_inr_uses_indian_grouping(self):
        self.assertEqual(inr(1234567), "₹12,34,567")
        self.assertEqual(inr("450.50"), "₹450.50")

    def test_safe_cell(self):
        self.assertEqual(safe_cell("=1+1"), "'=1+1")
        self.assertEqual(safe_cell("Asha"), "Asha")

    def test_health_endpoint(self):
        self.assertEqual(self.client.get(reverse("health") + "?deep=1").json()["database"], "ok")
        with self.assertNumQueries(0):  # the plain check must never wake the database
            self.assertEqual(self.client.get(reverse("health")).json()["status"], "ok")


@override_settings(DEMO_MODE=False)
class QaRegressionTests(TestCase):
    """Bugs found in the QA pass, locked in so they can't come back."""

    def setUp(self):
        make_user("desk", roles.RECEPTION)
        self.client.login(username="desk", password=PASSWORD)
        self.doctor = make_doctor()
        self.patient = make_patient()

    def test_booking_redirects_to_printable_token_slip(self):
        response = self.client.post(reverse("opd_book"), {"patient": self.patient.pk, "doctor": self.doctor.pk})
        appt = Appointment.objects.get()
        self.assertRedirects(response, reverse("opd_slip", args=[appt.pk]))
        self.assertContains(self.client.get(response.url), "OPD token")

    def test_cancel_does_not_redirect_to_other_sites(self):
        appt = Appointment.objects.create(patient=self.patient, doctor=self.doctor, token=1)
        response = self.client.post(reverse("queue_cancel", args=[appt.pk]), {"next": "https://evil.example.com/"})
        self.assertEqual(response.url, reverse("opd_queue"))

    def test_bill_totals_match_with_and_without_annotation(self):
        from decimal import Decimal

        from hospital.models import Admission
        from hospital.services import add_charge, admit_patient

        from .factories import make_bed
        adm = admit_patient(self.patient, make_bed(), self.doctor, "Dengue")
        add_charge(adm, "LAB", "CBC", Decimal("450"))
        annotated = Admission.objects.with_totals().get(pk=adm.pk)
        self.assertEqual(annotated.bill_total, Admission.objects.get(pk=adm.pk).bill_total)

    def test_api_returns_json_only(self):
        response = self.client.get(reverse("api_beds"), HTTP_ACCEPT="text/html")
        self.assertEqual(response["Content-Type"], "application/json")

    def test_baby_age_is_shown_in_months(self):
        from datetime import timedelta

        from django.utils import timezone
        baby = make_patient("Baby Rao", "9876500000")
        baby.date_of_birth = timezone.localdate() - timedelta(days=100)
        self.assertTrue(baby.age_display.endswith("mo"))
