"""Role-based access control.

Three staff roles map to Django auth groups. Superusers are treated as Admin.
"""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

ADMIN = "Admin"
DOCTOR = "Doctor"
RECEPTION = "Reception"
LAB = "Lab"
PHARMACY = "Pharmacy"
ALL_ROLES = (ADMIN, DOCTOR, RECEPTION, LAB, PHARMACY)


def get_role(user):
    if not user.is_authenticated:
        return None
    if user.is_superuser:
        return ADMIN
    cached = getattr(user, "_hospiflow_role", None)
    if cached is None:
        names = set(user.groups.values_list("name", flat=True))
        cached = next((r for r in ALL_ROLES if r in names), "")
        user._hospiflow_role = cached
    return cached or None


def has_role(user, *roles):
    return get_role(user) in roles


def role_required(*roles):
    """View decorator: user must be logged in and hold one of `roles`."""

    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            if not has_role(request.user, *roles):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
