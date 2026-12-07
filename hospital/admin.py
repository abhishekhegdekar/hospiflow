from django.contrib import admin

from .models import Admission, Appointment, AuditLog, Bed, Charge, Department, Doctor, Patient, Ward


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ["name", "consultation_fee"]


@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    list_display = ["__str__", "department", "specialization", "room"]
    list_filter = ["department"]


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ["uhid", "full_name", "gender", "blood_group", "created_at"]
    search_fields = ["uhid", "full_name"]


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ["date", "token", "patient", "doctor", "status"]
    list_filter = ["status", "date", "doctor"]


@admin.register(Ward)
class WardAdmin(admin.ModelAdmin):
    list_display = ["name", "ward_type", "daily_rate"]


@admin.register(Bed)
class BedAdmin(admin.ModelAdmin):
    list_display = ["__str__", "status"]
    list_filter = ["ward", "status"]


class ChargeInline(admin.TabularInline):
    model = Charge
    extra = 0


@admin.register(Admission)
class AdmissionAdmin(admin.ModelAdmin):
    list_display = ["patient", "bed", "doctor", "status", "admitted_at", "discharged_at"]
    list_filter = ["status"]
    inlines = [ChargeInline]


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Audit entries are read-only, even for admins."""

    list_display = ["timestamp", "user", "action", "target", "detail"]
    list_filter = ["action"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
