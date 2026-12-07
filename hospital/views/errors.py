from django.shortcuts import render


def forbidden(request, exception=None):
    return render(request, "errors/error.html", {
        "code": 403, "title": "You don't have access to this page",
        "message": "Your role does not allow this action. Ask an administrator if you need access.",
    }, status=403)


def not_found(request, exception=None):
    return render(request, "errors/error.html", {
        "code": 404, "title": "Page not found", "message": "The page or record you are looking for does not exist.",
    }, status=404)


def server_error(request):
    return render(request, "errors/error.html", {
        "code": 500, "title": "Something went wrong", "message": "The error has been logged. Please try again.",
    }, status=500)
