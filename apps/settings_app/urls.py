from django.urls import path
from . import views

app_name = "settings_app"

urlpatterns = [
    path("", views.settings_view, name="index"),
    path("advanced/", views.advanced_settings_view, name="advanced"),
    path("folders/", views.folder_browser, name="folders"),
]
