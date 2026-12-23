from django.urls import path
from . import views

app_name = "xray"

urlpatterns = [
    path("", views.xray_list, name="list"),
    path("reference/", views.reference_home, name="reference"),
    path("reference/shortcuts/new/", views.shortcut_create, name="shortcut_create"),
    path("reference/shortcuts/<int:pk>/edit/", views.shortcut_update, name="shortcut_update"),
    path("reference/shortcuts/<int:pk>/delete/", views.shortcut_delete, name="shortcut_delete"),
    path("reference/abbreviations/new/", views.abbreviation_create, name="abbreviation_create"),
    path("reference/abbreviations/<int:pk>/edit/", views.abbreviation_update, name="abbreviation_update"),
    path("reference/abbreviations/<int:pk>/delete/", views.abbreviation_delete, name="abbreviation_delete"),
    path("reference/shortcuts.json", views.shortcuts_api, name="shortcuts_api"),

    path("new/", views.xray_create, name="create"),
    path("parse/", views.xray_parse, name="parse"),
    path("save/", views.xray_save, name="save"),
    path("bulk/", views.xray_bulk_action, name="bulk"),
    path("<int:pk>/", views.xray_detail, name="detail"),
    path("<int:pk>/edit/", views.xray_update, name="update"),
    path("<int:pk>/delete/", views.xray_delete, name="delete"),
    path("<int:pk>/restore/", views.xray_restore, name="restore"),
    path("<int:pk>/permanent-delete/", views.xray_permanent_delete, name="permanent_delete"),
]
