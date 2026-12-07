from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from hospital.views.auth import LoginView

admin.site.site_header = "HospiFlow administration"
admin.site.site_title = "HospiFlow admin"

urlpatterns = [
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("django-admin/", admin.site.urls),
    path("", include("hospital.urls")),
]

handler403 = "hospital.views.errors.forbidden"
handler404 = "hospital.views.errors.not_found"
handler500 = "hospital.views.errors.server_error"
