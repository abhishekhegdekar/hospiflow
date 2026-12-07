from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .. import roles
from ..exports import csv_response
from ..forms import LabOrderForm, LabResultForm
from ..models import Admission, Doctor, LabOrder, Patient
from ..services import ServiceError, audit, order_lab_test, record_lab_result

LAB_STAFF = (roles.ADMIN, roles.LAB)
CLINICAL = (roles.ADMIN, roles.DOCTOR, roles.LAB, roles.RECEPTION)  # reception prints reports for patients


@roles.role_required(*LAB_STAFF)
def lab_worklist(request):
    pending = LabOrder.objects.filter(status=LabOrder.ORDERED).select_related(
        "patient", "test", "ordered_by__user").order_by("-priority", "ordered_at")  # URGENT sorts before ROUTINE
    done = LabOrder.objects.filter(status=LabOrder.COMPLETED).select_related("patient", "test", "ordered_by__user")
    q = request.GET.get("q", "").strip()
    if q:
        done = done.filter(patient__uhid__iexact=q) | done.filter(patient__full_name__icontains=q)
    page = Paginator(done.order_by("-resulted_at"), 15).get_page(request.GET.get("page"))
    return render(request, "hospital/lab_worklist.html", {"pending": pending, "page": page, "q": q})


@roles.role_required(roles.DOCTOR, roles.ADMIN)
def lab_order(request, patient_pk):
    patient = get_object_or_404(Patient, pk=patient_pk)
    admission = Admission.objects.filter(patient=patient, status=Admission.ADMITTED).first()
    doctor = getattr(request.user, "doctor", None)
    form = LabOrderForm(request.POST or None)
    if doctor is None:
        # Admins may order on behalf of the admitting / most recent doctor.
        doctor = admission.doctor if admission else Doctor.objects.first()
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        order = order_lab_test(patient, d["test"], doctor, admission, d["priority"], d["clinical_notes"], request.user)
        billed = " and added to the inpatient bill" if order.admission_id else ""
        messages.success(request, f"{order.test.name} ordered{billed}.")
        if request.GET.get("from") == "queue":
            return redirect("my_queue")
        return redirect("patient_detail", pk=patient.pk)
    return render(request, "hospital/lab_order.html", {"form": form, "patient": patient, "admission": admission})


@roles.role_required(*LAB_STAFF)
def lab_result(request, pk):
    order = get_object_or_404(LabOrder.objects.select_related("patient", "test", "ordered_by__user"), pk=pk)
    form = LabResultForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            record_lab_result(order, d["result_value"], d["result_text"], d["remarks"], request.user)
        except ServiceError as exc:
            messages.error(request, str(exc))
        else:
            flag = f" Result is {order.flag.lower()}." if order.flag and order.flag != "NORMAL" else ""
            messages.success(request, f"{order.test.name} reported for {order.patient.full_name}.{flag}")
            return redirect("lab_worklist")
    return render(request, "hospital/lab_result.html", {"order": order, "form": form})


@roles.role_required(*CLINICAL)
def lab_report(request, pk):
    order = get_object_or_404(LabOrder.objects.select_related("patient", "test", "ordered_by__user", "resulted_by"), pk=pk)
    if order.status != LabOrder.COMPLETED:
        messages.info(request, "This test hasn't been reported yet.")
        return redirect("patient_detail", pk=order.patient_id)
    audit(request.user, "LAB_REPORT", order.patient.uhid, order.test.name)
    return render(request, "hospital/lab_report.html", {"o": order, "generated": timezone.now()})


@roles.role_required(*LAB_STAFF)
def lab_export(request):
    qs = LabOrder.objects.select_related("patient", "test", "ordered_by__user")
    audit(request.user, "EXPORT", "lab-orders", f"{qs.count()} rows")
    rows = (
        (o.pk, timezone.localtime(o.ordered_at).strftime("%Y-%m-%d %H:%M"), o.patient.uhid, o.patient.full_name,
         o.test.name, o.get_priority_display(), str(o.ordered_by), o.get_status_display(),
         o.result_value if o.result_value is not None else o.result_text, o.test.unit, o.flag, o.turnaround_minutes)
        for o in qs.iterator()
    )
    return csv_response("lab-orders", ["Order", "Ordered at", "UHID", "Patient", "Test", "Priority", "Doctor",
                                       "Status", "Result", "Unit", "Flag", "Turnaround (min)"], rows)
