from datetime import date
from decimal import Decimal

from django.contrib.auth.models import Group, User

from hospital import roles
from hospital.models import Bed, Department, Doctor, Patient, Ward

PASSWORD = "Test-pass-123"


def make_user(username, role):
    user = User.objects.create_user(username=username, password=PASSWORD, first_name=username.title())
    user.groups.add(Group.objects.get_or_create(name=role)[0])
    return user


def make_doctor(username="doc"):
    dept, _ = Department.objects.get_or_create(name="General Medicine")
    return Doctor.objects.create(user=make_user(username, roles.DOCTOR), department=dept, specialization="GP", room="101")


def make_patient(name="Asha Patil", phone="9876543210"):
    return Patient.objects.create(full_name=name, date_of_birth=date(1990, 1, 1), gender="F", phone=phone)


def make_bed(number="GA-01", rate="1500"):
    ward, _ = Ward.objects.get_or_create(name="General Ward A", defaults={"ward_type": "GENERAL", "daily_rate": Decimal(rate)})
    return Bed.objects.create(ward=ward, number=number)
