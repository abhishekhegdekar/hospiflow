from django.urls import path

from .api import views as api
from .views import audit, auth, beds, bookings, dashboard, lab, opd, patients, pharmacy
from .views.pages import health, privacy

urlpatterns = [
    path("", auth.home, name="home"),
    path("dashboard/", dashboard.dashboard, name="dashboard"),

    # Patients
    path("patients/", patients.patient_list, name="patient_list"),
    path("patients/new/", patients.patient_create, name="patient_create"),
    path("patients/export.csv", patients.patient_export, name="patient_export"),
    path("patients/<int:pk>/", patients.patient_detail, name="patient_detail"),
    path("patients/<int:pk>/edit/", patients.patient_edit, name="patient_edit"),
    path("patients/<int:pk>/vitals/new/", patients.vitals_add, name="vitals_add"),
    path("patients/<int:patient_pk>/lab-order/", lab.lab_order, name="lab_order"),

    # Pre-booked appointments
    path("bookings/", bookings.booking_list, name="booking_list"),
    path("bookings/new/", bookings.booking_create, name="booking_create"),
    path("bookings/slots/", bookings.slot_options, name="slot_options"),
    path("bookings/find/", bookings.booking_lookup, name="booking_lookup"),
    path("bookings/<int:pk>/", bookings.booking_detail, name="booking_detail"),
    path("bookings/<int:pk>/cancel/", bookings.booking_cancel, name="booking_cancel"),
    path("check-in/<str:code>/", bookings.booking_checkin, name="booking_checkin"),

    # Laboratory
    path("lab/", lab.lab_worklist, name="lab_worklist"),
    path("lab/export.csv", lab.lab_export, name="lab_export"),
    path("lab/<int:pk>/result/", lab.lab_result, name="lab_result"),
    path("lab/<int:pk>/report/", lab.lab_report, name="lab_report"),

    # Pharmacy
    path("pharmacy/", pharmacy.pharmacy, name="pharmacy"),
    path("pharmacy/medicines/new/", pharmacy.medicine_create, name="medicine_create"),
    path("pharmacy/medicines/<int:pk>/", pharmacy.medicine_detail, name="medicine_detail"),
    path("pharmacy/receive/", pharmacy.stock_receive, name="stock_receive"),
    path("pharmacy/export.csv", pharmacy.stock_export, name="stock_export"),
    path("pharmacy/batches/<int:pk>/write-off/", pharmacy.batch_write_off, name="batch_write_off"),

    # OPD (outpatient) queue
    path("opd/", opd.opd_queue, name="opd_queue"),
    path("opd/book/", opd.book, name="opd_book"),
    path("opd/export.csv", opd.opd_export, name="opd_export"),
    path("opd/my-queue/", opd.my_queue, name="my_queue"),
    path("opd/<int:pk>/slip/", opd.token_slip, name="opd_slip"),
    path("opd/call-next/", opd.queue_call_next, name="queue_call_next"),
    path("opd/<int:pk>/complete/", opd.queue_complete, name="queue_complete"),
    path("opd/<int:pk>/cancel/", opd.queue_cancel, name="queue_cancel"),
    path("display/", opd.display_board, name="display_board"),
    path("display/data/", opd.display_data, name="display_data"),

    # Beds, admissions and billing
    path("beds/", beds.bed_board, name="bed_board"),
    path("beds/<int:pk>/ready/", beds.bed_ready, name="bed_ready"),
    path("admissions/", beds.admission_list, name="admission_list"),
    path("admissions/new/", beds.admit, name="admit"),
    path("admissions/export.csv", beds.admission_export, name="admission_export"),
    path("admissions/<int:pk>/", beds.admission_detail, name="admission_detail"),
    path("admissions/<int:pk>/discharge/", beds.discharge, name="discharge"),
    path("admissions/<int:pk>/summary/", beds.discharge_summary, name="discharge_summary"),
    path("admissions/<int:pk>/payments/", beds.payment_add, name="payment_add"),
    path("admissions/<int:pk>/dispense/", pharmacy.dispense, name="dispense"),
    path("admissions/<int:pk>/invoice/", beds.invoice, name="invoice"),

    # Audit
    path("audit/", audit.audit_log, name="audit_log"),
    path("audit/export.csv", audit.audit_export, name="audit_export"),

    # Misc
    path("privacy/", privacy, name="privacy"),
    path("healthz/", health, name="health"),

    # REST API
    path("api/v1/patients/", api.PatientList.as_view(), name="api_patients"),
    path("api/v1/queue/today/", api.TodayQueue.as_view(), name="api_queue"),
    path("api/v1/beds/availability/", api.BedAvailability.as_view(), name="api_beds"),
]
