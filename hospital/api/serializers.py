from rest_framework import serializers

from ..models import Appointment, Patient, Ward


class PatientSerializer(serializers.ModelSerializer):
    age = serializers.IntegerField(read_only=True)

    class Meta:
        model = Patient
        # Phone and address are left out on purpose: the API exposes the minimum.
        fields = ["id", "uhid", "full_name", "age", "gender", "blood_group", "created_at"]


class AppointmentSerializer(serializers.ModelSerializer):
    doctor = serializers.StringRelatedField()
    patient_uhid = serializers.CharField(source="patient.uhid")

    class Meta:
        model = Appointment
        fields = ["id", "date", "token", "patient_uhid", "doctor", "status", "created_at", "called_at", "completed_at"]


class WardAvailabilitySerializer(serializers.ModelSerializer):
    total = serializers.IntegerField()
    available = serializers.IntegerField()
    occupied = serializers.IntegerField()

    class Meta:
        model = Ward
        fields = ["id", "name", "ward_type", "daily_rate", "total", "available", "occupied"]
