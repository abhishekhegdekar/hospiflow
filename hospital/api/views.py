"""Read-only REST API (JSON) for integrations such as a mobile app or a
hospital-wide dashboard. Every endpoint needs a logged-in staff account."""
from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import generics
from rest_framework.permissions import BasePermission, IsAuthenticated

from .. import roles
from ..models import Appointment, Bed, Patient, Ward
from .serializers import AppointmentSerializer, PatientSerializer, WardAvailabilitySerializer


class IsStaffRole(BasePermission):
    def has_permission(self, request, view):
        return roles.get_role(request.user) is not None


class PatientList(generics.ListAPIView):
    """GET /api/v1/patients/?q=name-or-uhid"""

    serializer_class = PatientSerializer
    permission_classes = [IsAuthenticated, IsStaffRole]

    def get_queryset(self):
        qs = Patient.objects.all()
        q = self.request.query_params.get("q", "").strip()
        if q:
            qs = qs.filter(Q(full_name__icontains=q) | Q(uhid__iexact=q))
        return qs[:50]


class TodayQueue(generics.ListAPIView):
    """GET /api/v1/queue/today/"""

    serializer_class = AppointmentSerializer
    permission_classes = [IsAuthenticated, IsStaffRole]

    def get_queryset(self):
        return Appointment.objects.filter(date=timezone.localdate()).select_related("patient", "doctor__user")


class BedAvailability(generics.ListAPIView):
    """GET /api/v1/beds/availability/"""

    serializer_class = WardAvailabilitySerializer
    permission_classes = [IsAuthenticated, IsStaffRole]

    def get_queryset(self):
        return Ward.objects.annotate(
            total=Count("beds"),
            available=Count("beds", filter=Q(beds__status=Bed.AVAILABLE)),
            occupied=Count("beds", filter=Q(beds__status=Bed.OCCUPIED)),
        )
