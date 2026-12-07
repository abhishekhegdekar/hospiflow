from datetime import date

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .. import roles
from ..exports import csv_response
from ..forms import AppointmentForm, ConsultNotesForm
from ..models import Appointment, Doctor, Patient
from ..services import ServiceError, audit, book_appointment, call_next, cancel_appointment, complete_appointment

FRONT_DESK = (roles.ADMIN, roles.RECEPTION)


@roles.role_required(*FRONT_DESK)
def book(request):
    initial = {}
    if request.GET.get("patient"):
        initial["patient"] = get_object_or_404(Patient, pk=request.GET["patient"])
    form = AppointmentForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            appt = book_appointment(
                form.cleaned_data["patient"], form.cleaned_data["doctor"], form.cleaned_data["reason"], request.user
            )
        except ServiceError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(
                request, f"Token {appt.token} issued to {appt.patient.full_name} for {appt.doctor} (Room {appt.doctor.room})."
            )
            return redirect("opd_slip", pk=appt.pk)
    return render(request, "hospital/book.html", {"form": form})


@roles.role_required(*FRONT_DESK)
def token_slip(request, pk):
    """Printable token slip handed to the patient at the front desk."""
    appt = get_object_or_404(Appointment.objects.select_related("patient", "doctor__user", "doctor__department"), pk=pk)
    ahead = Appointment.objects.filter(
        doctor=appt.doctor, date=appt.date, token__lt=appt.token, status=Appointment.WAITING
    ).count()
    return render(request, "hospital/token_slip.html", {"appt": appt, "ahead": ahead})


@roles.role_required(*FRONT_DESK)
def opd_queue(request):
    """Front desk view of today's OPD across all doctors."""
    today = timezone.localdate()
    doctors = Doctor.objects.select_related("user", "department")
    selected = request.GET.get("doctor", "")
    visits = Appointment.objects.filter(date=today).exclude(status=Appointment.BOOKED).select_related(
        "patient", "doctor__user")
    expected = Appointment.objects.filter(date=today, status=Appointment.BOOKED).select_related(
        "patient", "doctor__user").order_by("slot_time")
    if selected.isdigit():
        visits = visits.filter(doctor_id=selected)
        expected = expected.filter(doctor_id=selected)
    summary = []
    for d in doctors:
        mine = [v for v in visits if v.doctor_id == d.id] if not selected or selected == str(d.id) else []
        current = next((v for v in mine if v.status == Appointment.IN_CONSULT), None)
        summary.append({
            "doctor": d,
            "waiting": sum(1 for v in mine if v.status == Appointment.WAITING),
            "done": sum(1 for v in mine if v.status == Appointment.DONE),
            "current": current,
        })
    # Front desk mostly needs who is still waiting; completed visits are one tap away.
    show = request.GET.get("show", "active")
    active_statuses = (Appointment.WAITING, Appointment.IN_CONSULT)
    active_count = sum(1 for v in visits if v.status in active_statuses)
    total_count = len(visits)
    if show != "all":
        visits = [v for v in visits if v.status in active_statuses]
    # Patients in a room first, then everyone else in the order they arrived.
    visits = sorted(visits, key=lambda v: (v.status != Appointment.IN_CONSULT, v.created_at))
    return render(
        request,
        "hospital/opd_queue.html",
        {"visits": visits, "doctors": doctors, "selected": selected, "summary": summary, "today": today,
         "show": show, "active_count": active_count, "total_count": total_count, "expected": expected},
    )


@roles.role_required(roles.DOCTOR, roles.ADMIN)
def my_queue(request):
    """A doctor's own queue for today, with call-next and consultation notes."""
    doctor = getattr(request.user, "doctor", None)
    if doctor is None:
        messages.info(request, "Only doctor accounts have a personal queue. Showing the full OPD queue.")
        return redirect("opd_queue")
    today = timezone.localdate()
    visits = Appointment.objects.filter(doctor=doctor, date=today).exclude(
        status=Appointment.BOOKED).select_related("patient")
    current = next((v for v in visits if v.status == Appointment.IN_CONSULT), None)
    latest_vitals = current.patient.vitals.first() if current else None
    pending_labs = current.patient.lab_orders.filter(status="ORDERED").select_related("test") if current else []
    recent_labs = current.patient.lab_orders.filter(status="COMPLETED").select_related("test")[:4] if current else []
    expected_count = Appointment.objects.filter(doctor=doctor, date=today, status=Appointment.BOOKED).count()
    return render(
        request,
        "hospital/my_queue.html",
        {
            "doctor": doctor,
            "visits": visits,
            "current": current,
            "waiting": [v for v in visits if v.status == Appointment.WAITING],
            "notes_form": ConsultNotesForm(),
            "latest_vitals": latest_vitals,
            "pending_labs": pending_labs,
            "recent_labs": recent_labs,
            "expected_count": expected_count,
        },
    )


@require_POST
@roles.role_required(roles.DOCTOR)
def queue_call_next(request):
    nxt = call_next(request.user.doctor, request.user)
    if nxt:
        messages.success(request, f"Now calling token {nxt.token}: {nxt.patient.full_name}.")
    else:
        messages.info(request, "No patients are waiting.")
    return redirect("my_queue")


@require_POST
@roles.role_required(roles.DOCTOR)
def queue_complete(request, pk):
    appt = get_object_or_404(Appointment, pk=pk, doctor=request.user.doctor)
    form = ConsultNotesForm(request.POST)
    notes = form.cleaned_data["notes"] if form.is_valid() else ""
    try:
        complete_appointment(appt, notes, request.user)
        messages.success(request, f"Consultation for token {appt.token} completed.")
    except ServiceError as exc:
        messages.error(request, str(exc))
    return redirect("my_queue")


@require_POST
@roles.role_required(roles.ADMIN, roles.RECEPTION, roles.DOCTOR)
def queue_cancel(request, pk):
    appt = get_object_or_404(Appointment, pk=pk)
    if roles.has_role(request.user, roles.DOCTOR) and appt.doctor.user_id != request.user.id:
        messages.error(request, "You can only change your own patients' visits.")
        return redirect("my_queue")
    try:
        cancel_appointment(appt, request.user)
        messages.success(request, f"Token {appt.token} marked as cancelled / no-show.")
    except ServiceError as exc:
        messages.error(request, str(exc))
    return redirect(_safe_next(request, "opd_queue"))


def _safe_next(request, fallback):
    """Only follow ?next= links that stay on this site (prevents open redirects)."""
    target = request.POST.get("next", "")
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return fallback


def display_board(request):
    """Waiting-room TV screen. Public, so it shows token numbers and rooms only,
    never patient names."""
    return render(request, "hospital/display.html")


def display_data(request):
    """Feed for the waiting-room TV. Polled often, so it runs two queries in total."""
    today = timezone.localdate()
    serving, waiting = {}, {}
    active = (Appointment.objects.filter(date=today, status__in=[Appointment.IN_CONSULT, Appointment.WAITING])
              .order_by("token").values_list("doctor_id", "status", "token"))
    for doctor_id, status, token in active:
        if status == Appointment.IN_CONSULT:
            serving.setdefault(doctor_id, token)
        else:
            waiting.setdefault(doctor_id, []).append(token)
    rows = [{
        "doctor": str(d),
        "department": d.department.name,
        "room": d.room,
        "now_serving": serving.get(d.pk),
        "waiting": len(waiting.get(d.pk, [])),
        "next": waiting.get(d.pk, [])[:3],
    } for d in Doctor.objects.select_related("user", "department")]
    return JsonResponse({"updated": timezone.localtime().strftime("%I:%M %p"), "rows": rows})


def _parse_date(value, fallback):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return fallback


@roles.role_required(*FRONT_DESK)
def opd_export(request):
    today = timezone.localdate()
    start = _parse_date(request.GET.get("from"), today)
    end = _parse_date(request.GET.get("to"), today)
    if start > end:
        start, end = end, start
    qs = Appointment.objects.filter(date__range=(start, end)).select_related("patient", "doctor__user", "doctor__department")
    audit(request.user, "EXPORT", "opd", f"{start} to {end}, {qs.count()} rows")
    rows = (
        (a.date, a.token, a.patient.uhid, a.patient.full_name, str(a.doctor), a.doctor.department.name,
         a.get_status_display(), a.reason, timezone.localtime(a.created_at).strftime("%H:%M"),
         timezone.localtime(a.called_at).strftime("%H:%M") if a.called_at else "", a.wait_minutes)
        for a in qs.iterator()
    )
    return csv_response(
        f"opd-{start}-to-{end}",
        ["Date", "Token", "UHID", "Patient", "Doctor", "Department", "Status", "Reason", "Booked at", "Called at", "Wait (min)"],
        rows,
    )
