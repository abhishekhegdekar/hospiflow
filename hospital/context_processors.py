from django.conf import settings

from . import roles as r


def roles(request):
    role = r.get_role(request.user) if hasattr(request, "user") else None
    return {
        "user_role": role,
        "is_admin": role == r.ADMIN,
        "is_doctor": role == r.DOCTOR,
        "is_reception": role == r.RECEPTION,
        "is_lab": role == r.LAB,
        "is_pharmacy": role == r.PHARMACY,
        "show_demo_logins": settings.SHOW_DEMO_LOGINS,
        "demo_password": settings.DEMO_PASSWORD if settings.SHOW_DEMO_LOGINS else "",
    }
