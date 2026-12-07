from datetime import timedelta

from django.contrib import messages
from django.db.models import Q, Sum
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .. import roles
from ..exports import csv_response
from ..forms import DispenseForm, MedicineForm, StockReceiveForm
from ..models import Admission, Medicine, StockBatch
from ..services import ServiceError, audit, dispense_medicine, receive_stock

PHARMACY_STAFF = (roles.ADMIN, roles.PHARMACY)
EXPIRY_WARNING_DAYS = 60


def stock_queryset():
    """Medicines annotated with usable stock (unexpired batches only)."""
    today = timezone.localdate()
    return Medicine.objects.annotate(
        stock=Coalesce(Sum("batches__quantity", filter=Q(batches__expiry_date__gt=today)), 0),
    )


def pharmacy_alerts():
    today = timezone.localdate()
    low = [m for m in stock_queryset() if m.stock <= m.reorder_level]
    expiring = StockBatch.objects.filter(
        quantity__gt=0, expiry_date__gt=today, expiry_date__lte=today + timedelta(days=EXPIRY_WARNING_DAYS)
    ).select_related("medicine")
    expired = StockBatch.objects.filter(quantity__gt=0, expiry_date__lte=today).select_related("medicine")
    return low, expiring, expired


@roles.role_required(*PHARMACY_STAFF)
def pharmacy(request):
    view = request.GET.get("view", "all")
    q = request.GET.get("q", "").strip()
    meds = stock_queryset()
    if q:
        meds = meds.filter(Q(name__icontains=q) | Q(generic_name__icontains=q))
    low, expiring, expired = pharmacy_alerts()
    low_ids = {m.id for m in low}
    if view == "low":
        meds = [m for m in meds if m.id in low_ids]
    return render(request, "hospital/pharmacy.html", {
        "meds": meds, "low_ids": low_ids, "low": low, "expiring": expiring, "expired": expired,
        "view": view, "q": q, "warning_days": EXPIRY_WARNING_DAYS,
    })


@roles.role_required(*PHARMACY_STAFF)
def medicine_detail(request, pk):
    med = get_object_or_404(stock_queryset(), pk=pk)
    batches = med.batches.order_by("expiry_date")
    recent = med.dispenses.select_related("admission__patient", "dispensed_by")[:15]
    return render(request, "hospital/medicine_detail.html", {
        "med": med, "batches": batches, "recent": recent, "today": timezone.localdate(),
    })


@roles.role_required(*PHARMACY_STAFF)
def medicine_create(request):
    form = MedicineForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        med = form.save()
        audit(request.user, "MEDICINE_ADD", med.name)
        messages.success(request, f"{med.name} added to the formulary. Now receive its first stock batch.")
        return redirect(f"{reverse('stock_receive')}?medicine={med.pk}")
    return render(request, "hospital/simple_form.html", {
        "form": form, "title": "Add a medicine", "back": "pharmacy", "submit": "Add medicine",
    })


@roles.role_required(*PHARMACY_STAFF)
def stock_receive(request):
    form = StockReceiveForm(request.POST or None, initial={"medicine": request.GET.get("medicine")})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            batch = receive_stock(d["medicine"], d["batch_no"].strip().upper(), d["expiry_date"], d["quantity"], request.user)
        except ServiceError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, f"Received {d['quantity']} × {batch.medicine.name} (batch {batch.batch_no}).")
            return redirect("medicine_detail", pk=batch.medicine_id)
    return render(request, "hospital/simple_form.html", {
        "form": form, "title": "Receive stock", "back": "pharmacy", "submit": "Add to stock",
        "help": "Expired batches are rejected. Receiving more of an existing batch adds to its quantity.",
    })


@require_POST
@roles.role_required(roles.ADMIN, roles.PHARMACY, roles.DOCTOR)
def dispense(request, pk):
    admission = get_object_or_404(Admission, pk=pk)
    form = DispenseForm(request.POST)
    if form.is_valid():
        try:
            d = dispense_medicine(admission, form.cleaned_data["medicine"], form.cleaned_data["quantity"], request.user)
        except ServiceError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, f"Dispensed {d.medicine.name} × {d.quantity}. Added ₹{d.charge.amount:,.2f} to the bill.")
    else:
        first = next(iter(form.errors.values()))[0]
        messages.error(request, f"Couldn't dispense: {first}")
    return redirect("admission_detail", pk=pk)


@roles.role_required(*PHARMACY_STAFF)
def stock_export(request):
    today = timezone.localdate()
    rows = []
    for b in StockBatch.objects.select_related("medicine").order_by("medicine__name", "expiry_date"):
        status = "Expired" if b.expiry_date <= today else (
            "Expiring soon" if b.expiry_date <= today + timedelta(days=EXPIRY_WARNING_DAYS) else "OK")
        rows.append((b.medicine.name, b.medicine.generic_name, b.medicine.get_form_display(), b.batch_no,
                     b.expiry_date, b.quantity, b.medicine.unit_price, b.quantity * b.medicine.unit_price, status))
    audit(request.user, "EXPORT", "pharmacy-stock", f"{len(rows)} rows")
    return csv_response("pharmacy-stock", ["Medicine", "Generic", "Form", "Batch", "Expiry", "Quantity",
                                           "Unit price", "Stock value", "Status"], rows)


@require_POST
@roles.role_required(*PHARMACY_STAFF)
def batch_write_off(request, pk):
    """Remove an expired batch from stock (quantity to zero), with an audit entry."""
    batch = get_object_or_404(StockBatch, pk=pk)
    if not batch.is_expired:
        messages.error(request, "Only expired batches can be written off.")
    else:
        audit(request.user, "WRITE_OFF", batch.medicine.name, f"Batch {batch.batch_no}, {batch.quantity} units")
        batch.quantity = 0
        batch.save(update_fields=["quantity"])
        messages.success(request, f"Batch {batch.batch_no} written off.")
    return redirect("medicine_detail", pk=batch.medicine_id)

