from datetime import timedelta
from decimal import Decimal

from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import TruncDate
from django.shortcuts import render
from django.utils import timezone

from .. import roles
from ..models import Admission, Appointment, Bed, Charge, Department, LabOrder, Patient, Ward
from .pharmacy import pharmacy_alerts


def _avg_wait_minutes(qs):
    """Average minutes from booking to being called, computed in the database."""
    avg = qs.filter(called_at__isnull=False).aggregate(
        w=Avg(ExpressionWrapper(F("called_at") - F("created_at"), output_field=DurationField()))
    )["w"]
    return round(avg.total_seconds() / 60) if avg is not None else None


def _revenue_since(start):
    """Revenue = charges added + room rent for stays discharged in the window."""
    charges = Charge.objects.filter(created_at__gte=start).aggregate(t=Sum("amount"))["t"] or Decimal("0")
    room = sum(
        (a.room_charges for a in Admission.objects.filter(discharged_at__gte=start).only(
            "room_rate", "admitted_at", "discharged_at")),
        Decimal("0"),
    )
    return charges + room


@roles.role_required(roles.ADMIN)
def dashboard(request):
    today = timezone.localdate()
    now = timezone.now()
    start_14 = today - timedelta(days=13)
    start_30 = now - timedelta(days=30)

    todays_visits = Appointment.objects.filter(date=today).exclude(
        status__in=[Appointment.CANCELLED, Appointment.BOOKED])
    # One query each for beds, patients and lab work instead of one per number.
    beds = Bed.objects.aggregate(
        total=Count("id"), occupied=Count("id", filter=Q(status=Bed.OCCUPIED)),
        cleaning=Count("id", filter=Q(status=Bed.CLEANING)))
    total_beds, occupied = beds["total"], beds["occupied"]
    people = Patient.objects.aggregate(total=Count("id"), new_30=Count("id", filter=Q(created_at__gte=start_30)))
    labs = LabOrder.objects.filter(status=LabOrder.ORDERED).aggregate(
        pending=Count("id"), urgent=Count("id", filter=Q(priority="URGENT")))

    kpis = {
        "patients": people["total"],
        "new_patients_30": people["new_30"],
        "opd_today": todays_visits.count(),
        "waiting_now": todays_visits.filter(status=Appointment.WAITING).count(),
        "avg_wait_today": _avg_wait_minutes(todays_visits),
        "avg_wait_30": _avg_wait_minutes(Appointment.objects.filter(created_at__gte=start_30)),
        "occupied": occupied,
        "total_beds": total_beds,
        "occupancy_pct": round(occupied * 100 / total_beds) if total_beds else 0,
        "cleaning": beds["cleaning"],
        "revenue_30": _revenue_since(start_30),
        "admitted_now": Admission.objects.filter(status=Admission.ADMITTED).count(),
    }

    # Pre-booked visits: what share of patients who booked never turned up?
    past_bookings = Appointment.objects.filter(booking_code__isnull=False, date__lt=today, date__gte=start_30.date())
    total_booked = past_bookings.count()
    no_shows = past_bookings.filter(status__in=[Appointment.BOOKED, Appointment.CANCELLED]).count()
    kpis["no_show_pct"] = round(no_shows * 100 / total_booked) if total_booked else None
    kpis["booked_today"] = Appointment.objects.filter(date=today, status=Appointment.BOOKED).count()

    low, expiring, expired = pharmacy_alerts()
    kpis["low_stock"] = len(low)
    kpis["expiring"] = expiring.count() + expired.count()
    kpis["labs_pending"], kpis["labs_urgent"] = labs["pending"], labs["urgent"]
    kpis["dues"] = sum(
        (a.balance_due for a in Admission.objects.with_totals().filter(status=Admission.DISCHARGED)), Decimal("0"))

    # OPD visits per day for the last 14 days (days with no visits show as 0).
    per_day = dict(
        Appointment.objects.filter(date__gte=start_14)
        .exclude(status__in=[Appointment.CANCELLED, Appointment.BOOKED])
        .values_list("date")
        .annotate(n=Count("id"))
    )
    days = [start_14 + timedelta(days=i) for i in range(14)]
    opd_trend = {"labels": [d.strftime("%d %b") for d in days], "values": [per_day.get(d, 0) for d in days]}

    by_dept = (
        Department.objects.annotate(
            n=Count("doctors__appointments", filter=Q(doctors__appointments__created_at__gte=start_30))
        )
        .order_by("-n")
    )
    dept_chart = {"labels": [d.name for d in by_dept], "values": [d.n for d in by_dept]}

    wards = Ward.objects.annotate(
        occupied=Count("beds", filter=Q(beds__status=Bed.OCCUPIED)),
        available=Count("beds", filter=Q(beds__status=Bed.AVAILABLE)),
        cleaning=Count("beds", filter=Q(beds__status=Bed.CLEANING)),
    )
    ward_chart = {
        "labels": [w.name for w in wards],
        "occupied": [w.occupied for w in wards],
        "available": [w.available for w in wards],
        "cleaning": [w.cleaning for w in wards],
    }

    by_cat = dict(
        Charge.objects.filter(created_at__gte=start_30).values_list("category").annotate(t=Sum("amount"))
    )
    labels = dict(Charge.CATEGORIES)
    room_total = kpis["revenue_30"] - sum(by_cat.values(), Decimal("0"))
    revenue_chart = {
        "labels": ["Room rent"] + [labels[c] for c in by_cat],
        "values": [float(room_total)] + [float(v) for v in by_cat.values()],
    }

    recent_admissions = Admission.objects.with_totals().select_related("patient", "bed__ward", "doctor__user")[:6]

    return render(
        request,
        "hospital/dashboard.html",
        {
            "kpis": kpis,
            "charts": {"opd": opd_trend, "dept": dept_chart, "wards": ward_chart, "revenue": revenue_chart},
            "recent_admissions": recent_admissions,
        },
    )
