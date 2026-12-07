from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .. import roles
from ..exports import csv_response
from ..forms import PatientForm, VitalsForm
from ..models import Patient
from ..services import audit

STAFF = (roles.ADMIN, roles.DOCTOR, roles.RECEPTION)
FRONT_DESK = (roles.ADMIN, roles.RECEPTION)


def _search(request):
    qs = Patient.objects.all()
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(full_name__icontains=q) | Q(uhid__iexact=q) | Q(phone__endswith=q))
    gender = request.GET.get("gender", "")
    if gender in dict(Patient.GENDERS):
        qs = qs.filter(gender=gender)
    return qs, q


@roles.role_required(*STAFF)
def patient_list(request):
    qs, q = _search(request)
    page = Paginator(qs, 15).get_page(request.GET.get("page"))
    return render(request, "hospital/patient_list.html", {"page": page, "q": q, "genders": Patient.GENDERS})


@roles.role_required(*FRONT_DESK)
def patient_create(request):
    form = PatientForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        # Warn instead of silently creating a duplicate record.
        duplicate = Patient.objects.filter(
            phone=form.cleaned_data["phone"], full_name__iexact=form.cleaned_data["full_name"]
        ).first()
        if duplicate and "confirm_duplicate" not in request.POST:
            messages.warning(
                request,
                f"A patient with this name and phone already exists ({duplicate.uhid}). "
                "Open that record, or submit again to create a new one anyway.",
            )
            return render(request, "hospital/patient_form.html", {"form": form, "duplicate": duplicate})
        patient = form.save()
        audit(request.user, "CREATE", patient.uhid, "Patient registered")
        messages.success(request, f"Registered {patient.full_name}. UHID: {patient.uhid}")
        return redirect("patient_detail", pk=patient.pk)
    return render(request, "hospital/patient_form.html", {"form": form})


@roles.role_required(*FRONT_DESK)
def patient_edit(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    form = PatientForm(request.POST or None, instance=patient)
    if request.method == "POST" and form.is_valid():
        changed = ", ".join(form.changed_data) or "no fields"
        form.save()
        audit(request.user, "UPDATE", patient.uhid, f"Changed: {changed}")
        messages.success(request, "Patient details updated.")
        return redirect("patient_detail", pk=patient.pk)
    return render(request, "hospital/patient_form.html", {"form": form, "patient": patient})


@roles.role_required(*STAFF)
def patient_detail(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    audit(request.user, "VIEW", patient.uhid)
    appointments = patient.appointments.select_related("doctor__user", "doctor__department").order_by("-date", "-token")
    admissions = patient.admissions.with_totals().select_related("bed__ward", "doctor__user")
    return render(
        request,
        "hospital/patient_detail.html",
        {
            "patient": patient,
            "appointments": appointments[:20],
            "admissions": admissions[:20],
            "lab_orders": patient.lab_orders.select_related("test", "ordered_by__user")[:20],
            "vitals": patient.vitals.select_related("recorded_by")[:8],
        },
    )


@roles.role_required(roles.ADMIN, roles.DOCTOR, roles.RECEPTION)
def vitals_add(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    form = VitalsForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        vitals = form.save(commit=False)
        vitals.patient = patient
        vitals.recorded_by = request.user
        vitals.save()
        audit(request.user, "VITALS", patient.uhid, f"BP {vitals.bp}, SpO2 {vitals.spo2}")
        alert = f" Check: {', '.join(vitals.alerts)}." if vitals.alerts else ""
        messages.success(request, f"Vitals recorded.{alert}")
        if request.GET.get("from") == "queue":
            return redirect("my_queue")
        return redirect("patient_detail", pk=patient.pk)
    return render(request, "hospital/vitals_form.html", {"form": form, "patient": patient})


@roles.role_required(*FRONT_DESK)
def patient_export(request):
    qs, q = _search(request)
    audit(request.user, "EXPORT", "patients", f"{qs.count()} rows, filter='{q}'")
    rows = (
        (p.uhid, p.full_name, p.age, p.get_gender_display(), p.blood_group, p.phone, p.created_at.date())
        for p in qs.iterator()
    )
    return csv_response(
        "patients", ["UHID", "Name", "Age", "Gender", "Blood group", "Phone", "Registered on"], rows
    )
