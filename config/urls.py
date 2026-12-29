from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from apps.api import views as api_views

urlpatterns = [
    path("django-admin/", admin.site.urls),  # Django's own admin, separate from app's Admin Mode
    path("", include("apps.core.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("patients/", include("apps.patients.urls")),
    path("ua/", include("apps.ua.urls")),
    path("xray/", include("apps.xray.urls")),
    path("settings/", include("apps.settings_app.urls")),
    path("settings/backups/", include("apps.backups.urls")),
    path("api/", include("apps.patients.api_urls")),
    path("api/v1/patients/", api_views.patients, name="api_patients"),
    path("settings/api-keys/", include("apps.api.urls")),
    path("chat/", include("apps.chat.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
