"""Pre-booked OPD appointments with time slots and QR check-in."""
from datetime import date, timedelta

import segno
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .. import roles
from ..forms import SlotBookingForm
from ..models import Appointment, Doctor, Patient
from ..services import BOOKING_WINDOW_DAYS, ServiceError, available_slots, book_slot, cancel_appointment, check_in

FRONT_DESK = (roles.ADMIN, roles.RECEPTION)


def _parse_date(value, fallback=None):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return fallback


@roles.role_required(*FRONT_DESK)
def booking_list(request):
    today = timezone.localdate()
    day = _parse_date(request.GET.get("date"), today)
    bookings = (
        Appointment.objects.filter(date=day, slot_time__isnull=False)
        .select_related("patient", "doctor__user", "doctor__department")
        .order_by("slot_time", "doctor__user__first_name")
    )
    days = [today + timedelta(days=i) for i in range(7)]
    counts = {d: 0 for d in days}
    for d in (Appointment.objects.filter(date__in=days, slot_time__isnull=False)
              .exclude(status=Appointment.CANCELLED).values_list("date", flat=True)):
        counts[d] += 1
    return render(request, "hospital/booking_list.html", {
        "bookings": bookings, "day": day, "today": today,
        "strip": [(d, counts[d]) for d in days],
        "prev": day - timedelta(days=1), "next": day + timedelta(days=1),
    })


@roles.role_required(*FRONT_DESK)
def booking_create(request):
    initial = {}
    if request.GET.get("patient"):
        initial["patient"] = get_object_or_404(Patient, pk=request.GET["patient"])
    form = SlotBookingForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            appt = book_slot(d["patient"], d["doctor"], d["date"], d["slot"], d["reason"], request.user)
        except ServiceError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, f"Booked {appt.patient.full_name} with {appt.doctor} on {appt.date:%d %b} at {appt.slot_time:%I:%M %p}.")
            return redirect("booking_detail", pk=appt.pk)
    return render(request, "hospital/booking_form.html", {
        "form": form, "max_date": (timezone.localdate() + timedelta(days=BOOKING_WINDOW_DAYS)).isoformat(),
    })


@roles.role_required(*FRONT_DESK)
def slot_options(request):
    """JSON list of free slots for the booking form."""
    doctor = Doctor.objects.filter(pk=request.GET.get("doctor") or 0).first()
    day = _parse_date(request.GET.get("date"))
    today = timezone.localdate()
    if not doctor or not day or day < today or day > today + timedelta(days=BOOKING_WINDOW_DAYS):
        return JsonResponse({"slots": []})
    slots = available_slots(doctor, day)
    return JsonResponse({"slots": [{"value": t.strftime("%H:%M"), "label": t.strftime("%I:%M %p")} for t in slots]})


def _qr_svg(url):
    # Inline SVG: no image request, works with the strict CSP, prints sharply.
    return segno.make(url, error="m").svg_inline(scale=4, dark="#0f172a", border=2)


@roles.role_required(*FRONT_DESK)
def booking_detail(request, pk):
    appt = get_object_or_404(Appointment.objects.select_related("patient", "doctor__user", "doctor__department"),
                             pk=pk, booking_code__isnull=False)
    checkin_url = request.build_absolute_uri(reverse("booking_checkin", args=[appt.booking_code]))
    usable = appt.status == Appointment.BOOKED and not appt.is_no_show
    return render(request, "hospital/booking_detail.html", {
        "appt": appt, "usable": usable, "qr": _qr_svg(checkin_url) if usable else ""})


@roles.role_required(*FRONT_DESK)
def booking_checkin(request, code):
    """Opened by scanning the QR code on the patient's booking slip."""
    appt = get_object_or_404(Appointment.objects.select_related("patient", "doctor__user"), booking_code=code.upper())
    if request.method == "POST":
        try:
            appt = check_in(appt, request.user)
        except ServiceError as exc:
            messages.error(request, str(exc))
            return redirect("booking_checkin", code=appt.booking_code)
        messages.success(request, f"{appt.patient.full_name} checked in. Token {appt.token}.")
        return redirect("opd_slip", pk=appt.pk)
    return render(request, "hospital/booking_checkin.html", {"appt": appt, "today": timezone.localdate()})


@roles.role_required(*FRONT_DESK)
def booking_lookup(request):
    """Check in by typing the 8-character code when there's no scanner."""
    code = request.GET.get("code", "").strip().upper()
    if code and Appointment.objects.filter(booking_code=code).exists():
        return redirect("booking_checkin", code=code)
    if code:
        messages.error(request, f"No booking found for code {code}.")
    return redirect("booking_list")


@require_POST
@roles.role_required(*FRONT_DESK)
def booking_cancel(request, pk):
    appt = get_object_or_404(Appointment, pk=pk, status=Appointment.BOOKED)
    try:
        cancel_appointment(appt, request.user)
        messages.success(request, "Booking cancelled. The slot is free again.")
    except ServiceError as exc:
        messages.error(request, str(exc))
    return redirect(f"{reverse('booking_list')}?date={appt.date.isoformat()}")
