from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .. import roles
from ..exports import csv_response
from ..forms import AdmissionForm, ChargeForm, DischargeForm, DispenseForm, PaymentForm
from ..models import Admission, Bed, Ward
from ..services import (
    ServiceError, add_charge, admit_patient, audit, discharge_patient, mark_bed_ready, record_payment,
)

STAFF = (roles.ADMIN, roles.DOCTOR, roles.RECEPTION)
WARD_STAFF = STAFF + (roles.PHARMACY,)  # pharmacy needs admissions to dispense
FRONT_DESK = (roles.ADMIN, roles.RECEPTION)


@roles.role_required(*STAFF)
def bed_board(request):
    wards = Ward.objects.annotate(
        total=Count("beds"),
        free=Count("beds", filter=Q(beds__status=Bed.AVAILABLE)),
    ).prefetch_related("beds")
    active = {
        a.bed_id: a
        for a in Admission.objects.filter(status=Admission.ADMITTED).select_related("patient")
    }
    ward_rows = [
        {"ward": w, "beds": [{"bed": b, "admission": active.get(b.id)} for b in w.beds.all()]}
        for w in wards
    ]
    counts = {
        "available": Bed.objects.filter(status=Bed.AVAILABLE).count(),
        "occupied": Bed.objects.filter(status=Bed.OCCUPIED).count(),
        "cleaning": Bed.objects.filter(status=Bed.CLEANING).count(),
    }
    return render(request, "hospital/bed_board.html", {"ward_rows": ward_rows, "counts": counts})


@roles.role_required(*FRONT_DESK)
def admit(request):
    initial = {}
    if request.GET.get("bed"):
        initial["bed"] = request.GET["bed"]
    if request.GET.get("patient"):
        initial["patient"] = request.GET["patient"]
    form = AdmissionForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            admission = admit_patient(
                form.cleaned_data["patient"], form.cleaned_data["bed"], form.cleaned_data["doctor"],
                form.cleaned_data["diagnosis"], request.user,
            )
        except ServiceError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, f"{admission.patient.full_name} admitted to {admission.bed}.")
            return redirect("admission_detail", pk=admission.pk)
    return render(request, "hospital/admit.html", {"form": form})


@roles.role_required(*WARD_STAFF)
def admission_list(request):
    qs = Admission.objects.with_totals().select_related("patient", "bed__ward", "doctor__user")
    status = request.GET.get("status", "")
    if status in dict(Admission.STATUSES):
        qs = qs.filter(status=status)
    page = Paginator(qs, 15).get_page(request.GET.get("page"))
    return render(request, "hospital/admission_list.html", {"page": page, "status": status, "statuses": Admission.STATUSES})


@roles.role_required(*WARD_STAFF)
def admission_detail(request, pk):
    admission = get_object_or_404(Admission.objects.select_related("patient", "bed__ward", "doctor__user"), pk=pk)
    form = ChargeForm(request.POST or None)
    if request.method == "POST" and not roles.has_role(request.user, *STAFF):
        raise PermissionDenied
    if request.method == "POST" and form.is_valid():
        try:
            add_charge(admission, form.cleaned_data["category"], form.cleaned_data["description"],
                       form.cleaned_data["amount"], request.user)
        except ServiceError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Charge added to the running bill.")
            return redirect("admission_detail", pk=pk)
    return render(
        request,
        "hospital/admission_detail.html",
        {
            "a": admission,
            "charges": admission.charges.select_related("added_by"),
            "form": form,
            "payment_form": PaymentForm(initial={"amount": admission.balance_due or None, "method": "UPI"}),
            "dispense_form": DispenseForm(),
            "payments": admission.payments.select_related("received_by"),
            "lab_orders": admission.lab_orders.select_related("test"),
            "can_dispense": roles.has_role(request.user, roles.ADMIN, roles.PHARMACY, roles.DOCTOR),
            "can_bill": roles.has_role(request.user, roles.ADMIN, roles.RECEPTION),
            "can_charge": roles.has_role(request.user, *STAFF),
        },
    )


@require_POST
@roles.role_required(roles.ADMIN, roles.RECEPTION)
def payment_add(request, pk):
    admission = get_object_or_404(Admission, pk=pk)
    form = PaymentForm(request.POST)
    if form.is_valid():
        d = form.cleaned_data
        try:
            record_payment(admission, d["amount"], d["method"], d["reference"], request.user)
        except ServiceError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, f"Payment of ₹{d['amount']:,.2f} recorded.")
    else:
        messages.error(request, "Enter a valid amount and payment method.")
    return redirect("admission_detail", pk=pk)


@roles.role_required(roles.ADMIN, roles.DOCTOR)
def discharge(request, pk):
    """Doctors (or admin) write the discharge summary and discharge the patient."""
    admission = get_object_or_404(Admission.objects.select_related("patient", "bed__ward"), pk=pk)
    if admission.status != Admission.ADMITTED:
        return redirect("discharge_summary", pk=pk)
    form = DischargeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            discharge_patient(admission, request.user, form.cleaned_data["summary"])
        except ServiceError as exc:
            messages.error(request, str(exc))
            return redirect("admission_detail", pk=pk)
        messages.success(request, "Patient discharged. The discharge summary and final bill are ready to print.")
        return redirect("discharge_summary", pk=pk)
    return render(request, "hospital/discharge_form.html", {"a": admission, "form": form})


@roles.role_required(*STAFF)
def discharge_summary(request, pk):
    admission = get_object_or_404(
        Admission.objects.with_totals().select_related("patient", "bed__ward", "doctor__user", "doctor__department"), pk=pk)
    audit(request.user, "SUMMARY", admission.patient.uhid, f"Admission {admission.pk}")
    return render(request, "hospital/discharge_summary.html", {
        "a": admission,
        "labs": admission.lab_orders.filter(status="COMPLETED").select_related("test"),
        "medicines": admission.dispenses.select_related("medicine"),
        "vitals": admission.patient.vitals.filter(recorded_at__gte=admission.admitted_at).first(),
        "generated": timezone.now(),
    })


@require_POST
@roles.role_required(*STAFF)
def bed_ready(request, pk):
    try:
        mark_bed_ready(get_object_or_404(Bed, pk=pk), request.user)
        messages.success(request, "Bed marked as ready.")
    except ServiceError as exc:
        messages.error(request, str(exc))
    return redirect("bed_board")


@roles.role_required(*WARD_STAFF)
def invoice(request, pk):
    admission = get_object_or_404(Admission.objects.select_related("patient", "bed__ward", "doctor__user"), pk=pk)
    audit(request.user, "INVOICE", admission.patient.uhid, f"Admission {admission.pk}")
    return render(
        request,
        "hospital/invoice.html",
        {"a": admission, "charges": admission.charges.all(), "payments": admission.payments.all(),
         "generated": timezone.now()},
    )


@roles.role_required(roles.ADMIN)
def admission_export(request):
    qs = Admission.objects.with_totals().select_related("patient", "bed__ward", "doctor__user").annotate(
        other=F("charges_sum")
    )
    audit(request.user, "EXPORT", "admissions", f"{qs.count()} rows")
    rows = (
        (a.pk, a.patient.uhid, a.patient.full_name, str(a.bed), str(a.doctor), a.diagnosis, a.get_status_display(),
         timezone.localtime(a.admitted_at).strftime("%Y-%m-%d %H:%M"),
         timezone.localtime(a.discharged_at).strftime("%Y-%m-%d %H:%M") if a.discharged_at else "",
         a.days_stayed, a.room_charges, a.other, a.room_charges + a.other, a.paid_total,
         max(a.room_charges + a.other - a.paid_total, 0))
        for a in qs.iterator()
    )
    return csv_response(
        "admissions-billing",
        ["Admission", "UHID", "Patient", "Bed", "Doctor", "Diagnosis", "Status", "Admitted", "Discharged",
         "Days", "Room charges", "Other charges", "Bill total", "Paid", "Balance due"],
        rows,
    )
