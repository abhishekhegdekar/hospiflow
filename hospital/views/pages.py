from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render


@login_required
def privacy(request):
    return render(request, "hospital/privacy.html")


def health(request):
    """Health check for Render and UptimeRobot.

    The plain check never touches the database. Render calls it every few
    seconds, and a query each time would stop the free Neon database from ever
    sleeping, which would use up its monthly compute allowance.
    Add ?deep=1 to also check the database.
    """
    if request.GET.get("deep") != "1":
        return JsonResponse({"status": "ok"})
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        db = "ok"
    except Exception:  # noqa: BLE001 - report, don't crash, on a health probe
        db = "error"
    status = 200 if db == "ok" else 503
    return JsonResponse({"status": "ok" if db == "ok" else "degraded", "database": db}, status=status)
