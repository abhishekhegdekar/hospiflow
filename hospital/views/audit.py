from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils import timezone

from .. import roles
from ..exports import csv_response
from ..models import AuditLog
from ..services import audit


def _filtered(request):
    qs = AuditLog.objects.select_related("user")
    action = request.GET.get("action", "")
    if action:
        qs = qs.filter(action=action)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(target__icontains=q)
    return qs, action, q


@roles.role_required(roles.ADMIN)
def audit_log(request):
    qs, action, q = _filtered(request)
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    actions = AuditLog.objects.order_by("action").values_list("action", flat=True).distinct()
    return render(request, "hospital/audit_log.html", {"page": page, "action": action, "q": q, "actions": actions})


@roles.role_required(roles.ADMIN)
def audit_export(request):
    qs, action, q = _filtered(request)
    audit(request.user, "EXPORT", "audit-log", f"{qs.count()} rows")
    rows = (
        (timezone.localtime(e.timestamp).strftime("%Y-%m-%d %H:%M:%S"), e.user.username if e.user else "-",
         e.action, e.target, e.detail)
        for e in qs.iterator()
    )
    return csv_response("audit-log", ["Time", "User", "Action", "Record", "Detail"], rows)
