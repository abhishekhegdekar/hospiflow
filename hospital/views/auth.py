from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from .. import roles
from ..services import audit


def _client_ip(request):
    # Behind a hosting proxy the last X-Forwarded-For entry is the one the proxy
    # added itself; earlier entries can be faked by the client.
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return forwarded.split(",")[-1].strip() or request.META.get("REMOTE_ADDR", "")


class LoginView(auth_views.LoginView):
    """Login with a lockout after repeated failures, to slow password guessing."""

    template_name = "registration/login.html"
    redirect_authenticated_user = True

    def _key(self):
        username = (self.request.POST.get("username") or "").lower()[:150]
        return f"login-fail:{_client_ip(self.request)}:{username}"

    def post(self, request, *args, **kwargs):
        if cache.get(self._key(), 0) >= settings.LOGIN_MAX_ATTEMPTS:
            messages.error(request, "Too many failed attempts. Please wait 15 minutes and try again.")
            return redirect("login")
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        key = self._key()
        cache.set(key, cache.get(key, 0) + 1, settings.LOGIN_LOCKOUT_SECONDS)
        return super().form_invalid(form)

    def form_valid(self, form):
        cache.delete(self._key())
        response = super().form_valid(form)
        audit(self.request.user, "LOGIN", self.request.user.username)
        return response


@login_required
def home(request):
    """Send each role to the screen they use most."""
    role = roles.get_role(request.user)
    if role == roles.ADMIN:
        return redirect("dashboard")
    if role == roles.DOCTOR:
        return redirect("my_queue")
    if role == roles.RECEPTION:
        return redirect("opd_queue")
    if role == roles.LAB:
        return redirect("lab_worklist")
    if role == roles.PHARMACY:
        return redirect("pharmacy")
    raise PermissionDenied("Your account has no role yet. Ask an administrator to assign one.")
