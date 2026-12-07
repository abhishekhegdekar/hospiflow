from django.conf import settings

from .demo import ensure_today


class DemoTodayMiddleware:
    """In demo mode, make sure today's OPD queue has sample patients."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.DEMO_MODE and request.path not in ("/healthz/",):
            ensure_today()
        return self.get_response(request)


class SecurityHeadersMiddleware:
    """Extra browser protections not covered by Django's defaults."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith("/django-admin/"):
            return response  # Django's admin ships its own inline scripts.
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
        response.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
            "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
        )
        # Patient pages must not be stored by the browser or shared caches.
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            response.setdefault("Cache-Control", "no-store")
        return response
